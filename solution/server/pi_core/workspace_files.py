"""Workspace files for the UI (REST): request upload into input/, outputs in output/,
run progress and output checks.

Everything is bound to the persona's own workspace (workspace.workspace_path) and reads or
writes only flat files in its input/ and output/ folders. Path rules are the same as for the
MCP tools (output_check.resolve_workspace_file): no '..', no absolute paths, no symlinks.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from . import decomposition as dec
from . import output_check as oc
from . import policy
from . import workspace as ws
from .config import CONFIG_DIR, load_bundles
from .log import log_access

STEPS_FILE = CONFIG_DIR / "run_steps.yaml"
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
DATA_TYPES = (".json",)  # output/ also holds the agent's decomposition


class WorkspaceError(ValueError):
    def __init__(self, code: str, detail: str, status: int = 400):
        super().__init__(code)
        self.code, self.detail, self.status = code, detail, status


def _persona(persona_id: str) -> dict:
    persona = policy.get_persona(persona_id)
    if persona is None:
        raise WorkspaceError("unknown_persona", str(persona_id), 404)
    return persona


def _folder(persona: dict, folder: str) -> Path:
    root = ws.workspace_path(persona) / folder
    if not root.is_dir() or root.is_symlink():
        raise WorkspaceError("workspace_not_found", "Create the workspace first (POST /api/workspace).", 404)
    return root


def _types(extra: tuple = ()) -> tuple:
    return tuple(oc.load_rules().get("file_types") or []) + extra


def _check_name(name: str, types: tuple) -> str:
    name = (name or "").strip()
    if not NAME_RE.fullmatch(name) or ".." in name:
        raise WorkspaceError("path_not_allowed", "Use a plain file name without folders.")
    if not name.lower().endswith(types):
        raise WorkspaceError("unsupported_file", f"Supported: {', '.join(types)}.")
    return name


def _check_content(content: str) -> None:
    if not (content or "").strip():
        raise WorkspaceError("empty_file", "The file is empty.")
    if len(content.encode("utf-8")) > int(oc.load_rules().get("max_file_bytes", 5_000_000)):
        raise WorkspaceError("file_too_large", "The file is too large.")


def _write(root: Path, name: str, content: str) -> Path:
    target = root / name
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise WorkspaceError("path_not_allowed", "Use a plain file name without folders.")
    target.write_text(content, encoding="utf-8")
    return target


def _resolve(persona: dict, folder: str, file: str) -> Path:
    try:
        return oc.resolve_workspace_file(persona, folder, file)
    except oc.OutputCheckError as e:
        code = str(e)
        status = 404 if code == "not_found" else 400
        raise WorkspaceError(code, {"not_found": f"No such file in {folder}/."}.get(
            code, "Only plain files inside input/ or output/ of this workspace."), status)


def _file_info(path: Path, folder: str) -> dict:
    st = path.stat()
    return {"file": f"{folder}/{path.name}", "size": st.st_size, "mtime": st.st_mtime}


# ---------------------------------------------------------------- workspace


def workspace_info(persona_id: str) -> dict:
    persona = _persona(persona_id)
    path = ws.workspace_path(persona)
    return {"persona": persona_id, "path": str(path), "exists": (path / "opencode.json").is_file(),
            "command": f"cd {path} && opencode"}


def create_workspace(persona_id: str) -> dict:
    _persona(persona_id)
    ws.make_workspace(persona_id)
    log_access(persona_id, "ui:create_workspace")
    return workspace_info(persona_id)


# ---------------------------------------------------------------- request (input/)


def detect_customer(text: str) -> str | None:
    """Account bundle whose account key or title is named most often in the request text."""
    low = text.casefold()
    scores = {}
    for b in load_bundles():
        if b.group != "account" or not b.account:
            continue
        names = {b.account, (b.title or "").split("(")[0].strip()} - {""}
        scores[b.id] = sum(len(re.findall(rf"(?<!\w){re.escape(n.casefold())}(?!\w)", low)) for n in names)
    best = sorted(scores.items(), key=lambda kv: -kv[1])
    if not best or best[0][1] == 0 or (len(best) > 1 and best[1][1] == best[0][1]):
        return None
    return best[0][0]


def _request_view(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    text = oc.visible_text(raw, path.suffix.lower() in (".html", ".htm"))
    customer = detect_customer(text)
    out = {**_file_info(path, "input"), "customer_bundle_id": customer, "preview": dec.parse_request(text),
           "warnings": []}
    if customer is None:
        out["warnings"].append({"type": "customer_not_recognized",
                                "detail": "No registered account bundle is named in the request."})
    return out


def upload_request(persona_id: str, name: str, content: str) -> dict:
    persona = _persona(persona_id)
    root = _folder(persona, "input")
    name = _check_name(name, _types())
    _check_content(content)
    path = _write(root, name, content)
    log_access(persona_id, "ui:upload_request", query=name)
    return {**_request_view(path), "content": content}


def list_requests(persona_id: str) -> list[dict]:
    root = _folder(_persona(persona_id), "input")
    types = _types()
    return [_file_info(p, "input") for p in sorted(root.iterdir())
            if p.is_file() and not p.is_symlink() and p.suffix.lower() in types]


def read_request(persona_id: str, file: str) -> dict:
    path = _resolve(_persona(persona_id), "input", file)
    return {**_request_view(path), "content": path.read_text(encoding="utf-8", errors="replace")}


# ---------------------------------------------------------------- outputs (output/)


def list_outputs(persona_id: str) -> list[dict]:
    root = _folder(_persona(persona_id), "output")
    types = _types(DATA_TYPES)
    return [_file_info(p, "output") for p in sorted(root.iterdir())
            if p.is_file() and not p.is_symlink() and p.suffix.lower() in types]


def read_output(persona_id: str, file: str) -> dict:
    persona = _persona(persona_id)
    path = _resolve(persona, "output", file)
    if not path.is_file() or path.suffix.lower() not in _types(DATA_TYPES):
        raise WorkspaceError("unsupported_file", f"Supported: {', '.join(_types(DATA_TYPES))}.")
    log_access(persona_id, "ui:read_output", query=path.name)
    return {**_file_info(path, "output"), "content": path.read_text(encoding="utf-8", errors="replace")}


def write_output(persona_id: str, file: str, content: str) -> dict:
    persona = _persona(persona_id)
    root = _folder(persona, "output")
    raw = (file or "").strip()
    name = _check_name(raw[len("output/"):] if raw.startswith("output/") else raw, _types(DATA_TYPES))
    _check_content(content)
    path = _write(root, name, content)
    log_access(persona_id, "ui:write_output", query=name)
    return _file_info(path, "output")


def check_output(persona_id: str, file: str, audience: str, decomposition: str = "") -> dict:
    _persona(persona_id)
    result = oc.check_workspace_output(persona_id, file, audience, decomposition)
    if "error" in result:
        status = 404 if result["error"] in ("not_found", "unknown_persona") else 400
        raise WorkspaceError(result["error"], result["detail"], status)
    return result


def read_decomposition(persona_id: str, file: str = "", request: str = "") -> dict:
    steps = load_steps()
    file = file or next((s["file"] for s in steps["steps"] if s.get("id") == "decomposition"), "")
    plan = read_output(persona_id, file)
    try:
        data = json.loads(plan["content"])
    except ValueError:
        raise WorkspaceError("decomposition_invalid", "The decomposition file is not valid JSON.")
    return {"file": plan["file"], "decomposition": data,
            "check": oc.check_workspace_decomposition(persona_id, file, request)}


# ---------------------------------------------------------------- run progress


def load_steps() -> dict:
    data = yaml.safe_load(STEPS_FILE.read_text(encoding="utf-8")) or {}
    return {"steps": data.get("steps") or [], "documents": data.get("documents") or []}


def run_status(persona_id: str, check: bool = True) -> dict:
    """Which step files exist; optionally check the final documents."""
    persona = _persona(persona_id)
    root = _folder(persona, "output")
    cfg = load_steps()
    documents = []
    for d in cfg["documents"]:
        path = root / d["file"]
        doc = {"file": f"output/{d['file']}", "audience": d.get("audience"),
               "exists": path.is_file() and not path.is_symlink() and path.stat().st_size > 0}
        if check and doc["exists"]:
            dec_file = d.get("decomposition", "")
            if dec_file and not (root / dec_file).is_file():
                dec_file = ""
            r = oc.check_workspace_output(persona_id, d["file"], d.get("audience"), dec_file)
            if "error" in r:
                doc.update(ok=False, errors=1, warnings=0, error=r["error"])
            else:
                f = r["files"][0]
                doc.update(ok=f["ok"], errors=len(f.get("errors", [])), warnings=len(f.get("warnings", [])))
        documents.append(doc)
    steps = []
    for s in cfg["steps"]:
        step = {"id": s.get("id"), "title": s.get("title")}
        if s.get("check"):
            step["done"] = bool(documents) and all(d.get("ok") for d in documents)
        else:
            path = root / s["file"]
            ok = path.is_file() and not path.is_symlink() and path.stat().st_size > 0
            step.update(file=f"output/{s['file']}", done=ok, updated=path.stat().st_mtime if ok else None)
        steps.append(step)
    done = sum(1 for s in steps if s["done"])
    return {"persona": persona_id, "steps": steps, "documents": documents,
            "progress": round(done / len(steps), 3) if steps else 0.0}
