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
from . import md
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


_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{4}|\d{1,2}\s+[A-Za-zäÄ]+\.?\s+\d{4}")
_DEADLINE_RE = re.compile(r"due|deadline|submission|submit|frist|abgabe|einreich", re.I)


def request_meta(text: str) -> dict:
    """Title, subtitle, key facts and deadline read from the request's own structure:
    first headings, and two-column `| label | value |` rows (e.g. a header table)."""
    _, body = md.parse_frontmatter(text)
    heads = re.findall(r"^#{1,3}\s+(.+?)\s*$", body, re.M)
    facts, in_table = [], False
    for line in body.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
        if in_table and not cells and facts:
            break  # only the first two-column table (the request's header block)
        in_table = bool(cells) and len(cells) == 2
        if len(cells) == 2 and all(cells) and not re.fullmatch(r":?-{2,}:?", cells[0]):
            label, value = (re.sub(r"[*_`]", "", c).strip() for c in cells)
            if not re.match(r"^[A-Z]{1,4}-?\d", label):  # requirement rows have their own table
                facts.append({"label": label, "value": value})
    deadline = next((m.group(0) for f in facts if _DEADLINE_RE.search(f["label"])
                     for m in [_DATE_RE.search(f["value"])] if m), None)
    return {"title": heads[0] if heads else None, "subtitle": heads[1] if len(heads) > 1 else None,
            "deadline": deadline, "facts": facts}


def _request_view(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    text = oc.visible_text(raw, path.suffix.lower() in (".html", ".htm"))
    customer = detect_customer(text)
    out = {**_file_info(path, "input"), "customer_bundle_id": customer, **request_meta(text),
           "preview": dec.parse_request(text), "warnings": []}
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


def _latest_request(persona_id: str, file: str) -> Path:
    if file:
        return _resolve(_persona(persona_id), "input", file)
    files = list_requests(persona_id)
    if not files:
        raise WorkspaceError("not_found", "No request in input/ yet (POST /api/request).", 404)
    root = _folder(_persona(persona_id), "input")
    return root / max(files, key=lambda f: f["mtime"])["file"].split("/", 1)[1]


def recommend_bundles(persona_id: str, file: str = "", top: int = 3, relative: float = 0.5,
                      min_covered: int = 2) -> dict:
    """Bundles for a request: per requirement, a bundle among the `top` of suggest_bundles(requirement
    title + target) covers it if its score is at least `relative` × the best score for that
    requirement. Recommended = covers at least `min_covered` requirements, or is the customer's
    account bundle. Coverage is returned for every bundle. Only visible content counts."""
    from . import service

    path = _latest_request(persona_id, file)
    text = oc.visible_text(path.read_text(encoding="utf-8", errors="replace"), path.suffix.lower() in (".html", ".htm"))
    preview, meta = dec.parse_request(text), request_meta(text)
    customer = detect_customer(text)
    cards: dict[str, dict] = {}

    def card(bid: str) -> dict:
        return cards.setdefault(bid, {"bundle_id": bid, "recommended": False, "score": 0.0, "hits": 0,
                                      "covered_requirements": [], "examples": [], "reasons": []})

    overall = service.suggest_bundles(persona_id, " ".join(filter(None, [meta["title"], meta["subtitle"]]))
                                      or text[:400])
    for g in overall:
        c = card(g["bundle_id"])
        c.update(score=g["score"], hits=g["hits"], selected=g["selected"])
        c["examples"] = [{"ref": t["ref"], "title": t["title"]} for t in g["top"]]
    for req in preview["requirements"]:
        groups = service.suggest_bundles(persona_id, f"{req['title']} {req['target']}")[:top]
        best = groups[0]["score"] if groups else 0
        for g in groups:
            if g["score"] < relative * best:
                continue
            c = card(g["bundle_id"])
            c["covered_requirements"].append(req["id"])
            c.setdefault("selected", g["selected"])
    if customer:
        visible = {b["id"] for b in service.list_bundles(persona_id) if b["size_visible"]}
        if customer in visible:
            card(customer)["reasons"].append("customer_account")
    for c in cards.values():
        if len(c["covered_requirements"]) >= min_covered:
            c["reasons"].append("covers_requirements")
        c["recommended"] = bool(c["reasons"])
        c.setdefault("selected", False)
    out = sorted(cards.values(), key=lambda c: (not c["recommended"], -len(c["covered_requirements"]), -c["score"]))
    log_access(persona_id, "ui:recommend_bundles", query=path.name,
               bundle=",".join(c["bundle_id"] for c in out if c["recommended"]) or None)
    return {"request": f"input/{path.name}", "customer_bundle_id": customer, "bundles": out}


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
