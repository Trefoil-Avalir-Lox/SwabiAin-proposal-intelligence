"""REST facade for the UI (contract: PLAN.md §3.1).

Run:  cd solution && .venv/bin/uvicorn server.api:app --host 127.0.0.1 --port 8000
`persona` here is the UI's simulated login; the MCP server takes it from PI_WORKSPACE only.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI, HTTPException, Query, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402
from starlette.exceptions import HTTPException as StarletteHTTPException  # noqa: E402

from server.pi_core import indexer, log, output_check, policy, service, state  # noqa: E402
from server.pi_core import workspace_files as wf  # noqa: E402
from server.pi_core.db import connect, get_kv  # noqa: E402
from server.pi_core.workspace import make_workspace, start_run, workspace_path  # noqa: E402

app = FastAPI(title="Proposal Intelligence API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?",
    allow_methods=["*"],
    allow_headers=["*"],
)


def _err(status: int, error: str, detail) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": error, "detail": detail})


@app.exception_handler(StarletteHTTPException)
async def _http_exc(_: Request, exc: StarletteHTTPException):
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return _err(exc.status_code, exc.detail["error"], exc.detail.get("detail"))
    return _err(exc.status_code, "http_error", exc.detail)


@app.exception_handler(wf.WorkspaceError)
async def _workspace_exc(_: Request, exc: wf.WorkspaceError):
    return _err(exc.status, exc.code, exc.detail)


@app.exception_handler(RequestValidationError)
async def _validation_exc(_: Request, exc: RequestValidationError):
    return _err(422, "invalid_request", [e.get("msg") for e in exc.errors()])


@app.exception_handler(Exception)
async def _any_exc(_: Request, exc: Exception):
    return _err(500, "internal_error", type(exc).__name__)


def _persona_or_404(persona: str) -> str:
    if not policy.get_persona(persona):
        raise HTTPException(404, {"error": "unknown_persona", "detail": persona})
    return persona


@app.get("/api/personas")
def personas():
    return [
        {"id": p["id"], "name": p.get("name"), "role": p.get("role"), "team": p.get("team"),
         "workspace_path": str(workspace_path(p))}
        for p in policy.list_personas()
    ]


@app.get("/api/bundles")
def bundles(persona: str = Query(...)):
    return service.list_bundles(_persona_or_404(persona))


@app.get("/api/suggest")
def suggest(persona: str = Query(...), q: str = Query(..., min_length=1)):
    return service.suggest_bundles(_persona_or_404(persona), q)


class SelectionBody(BaseModel):
    persona: str
    bundles: list[str]


@app.put("/api/selection")
def put_selection(body: SelectionBody):
    p = _persona_or_404(body.persona)
    try:
        sel = state.set_selection(p, body.bundles)
    except ValueError as e:
        raise HTTPException(400, {"error": "unknown_bundle", "detail": str(e)})
    log.log_access(p, "ui:select_bundles", query="replace:" + ",".join(body.bundles), bundle=",".join(sel))
    return {"persona": p, "bundles": sel}


@app.get("/api/selection")
def get_selection(persona: str = Query(...)):
    p = _persona_or_404(persona)
    return {"persona": p, "bundles": state.get_selection(p)}


class PreferencesBody(BaseModel):
    persona: str
    language: str


@app.get("/api/preferences")
def get_preferences(persona: str = Query(...)):
    p = _persona_or_404(persona)
    return {"persona": p, **state.get_preferences(p)}


@app.put("/api/preferences")
def put_preferences(body: PreferencesBody):
    p = _persona_or_404(body.persona)
    try:
        prefs = state.set_preferences(p, body.language)
    except ValueError as e:
        raise HTTPException(400, {"error": "unknown_language", "detail": str(e)})
    log.log_access(p, "ui:set_preferences", query="language:" + prefs["language"])
    return {"persona": p, **prefs}


@app.post("/api/reindex")
def reindex(persona: str, force: bool = True):
    p = _persona_or_404(persona)
    r = indexer.reindex(force=force)
    cards = service.list_bundles(p)
    return {"bundles": len(cards), "concepts": sum(card["size_visible"] for card in cards), "ms": r["ms"]}


@app.get("/api/log")
def access_log(persona: str, format: str = "json", limit: int = Query(1000, ge=1, le=1000)):
    if format not in ("json", "csv"):
        raise HTTPException(400, {"error": "invalid_format", "detail": "format must be json or csv"})
    rows = service.export_log(_persona_or_404(persona), limit)
    if format == "csv":
        return PlainTextResponse(log.to_csv(rows), media_type="text/csv",
                                 headers={"Content-Disposition": "attachment; filename=access-log.csv"})
    return rows


# --- Workspace: RfP upload, agent run, generated documents (local demo UI) -------------------

UI_DIR = Path(__file__).resolve().parents[1] / "ui"
DEFAULT_MODEL = "openrouter/~anthropic/claude-sonnet-latest"
_RUNS: dict[str, dict] = {}
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}")


def _workspace(persona: str) -> Path:
    p = policy.get_persona(_persona_or_404(persona))
    ws = workspace_path(p)
    if not (ws / "opencode.json").is_file():
        make_workspace(persona)
    return ws


def _safe_file(folder: Path, name: str) -> Path:
    if not _NAME.fullmatch(name) or ".." in name:
        raise HTTPException(400, {"error": "invalid_name", "detail": name})
    path = folder / name
    if path.resolve().parent != folder.resolve():
        raise HTTPException(400, {"error": "invalid_name", "detail": name})
    return path


def _files(folder: Path) -> list[dict]:
    if not folder.is_dir():
        return []
    return [{"name": f.name, "size": f.stat().st_size, "modified": f.stat().st_mtime}
            for f in sorted(folder.iterdir()) if f.is_file()]


class RfpBody(BaseModel):
    persona: str
    filename: str
    content: str


@app.post("/api/rfp")
def upload_rfp(body: RfpBody):
    ws = _workspace(body.persona)
    if not body.filename.lower().endswith(".md"):
        raise HTTPException(400, {"error": "invalid_format", "detail": "only .md files"})
    if not body.content.strip():
        raise HTTPException(400, {"error": "empty_file", "detail": body.filename})
    path = _safe_file(ws / "input", body.filename)
    path.parent.mkdir(exist_ok=True)
    path.write_text(body.content, encoding="utf-8")
    log.log_access(body.persona, "ui:upload_rfp", query=body.filename)
    return {"persona": body.persona, "file": body.filename, "inputs": _files(ws / "input")}


@app.get("/api/inputs")
def inputs(persona: str):
    return _files(_workspace(persona) / "input")


@app.get("/api/inputs/{name}")
def input_file(name: str, persona: str):
    path = _safe_file(_workspace(persona) / "input", name)
    if not path.is_file():
        raise HTTPException(404, {"error": "not_found", "detail": name})
    return PlainTextResponse(path.read_text(encoding="utf-8"))


class GenerateBody(BaseModel):
    persona: str
    rfp: str | None = None
    notes: str = ""
    skill: str = "bid-builder"
    model: str = DEFAULT_MODEL
    mode: str = "only"          # only = selected bundles only; focus = all bundles, selected ones first
    customer: str | None = None


def _run_status(persona: str) -> dict:
    run = _RUNS.get(persona)
    if not run:
        return {"state": "idle"}
    code = run["proc"].poll()
    if code is not None and "ended" not in run:
        run["ended"] = time.time()
    state_ = "running" if code is None else ("stopped" if run.get("stopped") else "done" if code == 0 else "failed")
    return {"state": state_, "exit_code": code, "started": run["started"], "model": run["model"],
            "elapsed": round((run.get("ended") or time.time()) - run["started"])}


@app.post("/api/generate")
def generate(body: GenerateBody):
    ws = _workspace(body.persona)
    if _run_status(body.persona)["state"] == "running":
        raise HTTPException(409, {"error": "already_running", "detail": body.persona})
    if body.skill not in ("bid-builder", "proposal-strategy"):
        raise HTTPException(400, {"error": "invalid_skill", "detail": body.skill})
    make_workspace(body.persona)  # refresh config and skills from the template
    src = f"the RfP in input/{_safe_file(ws / 'input', body.rfp).name}" if body.rfp else "the request in input/"
    msg = f"Use the {body.skill} skill to build the full proposal (A, B, C) for {src}."
    if body.customer:
        msg += f"\nThe customer account bundle is {body.customer}."
    if body.mode == "focus":
        focus = state.get_selection(body.persona)
        state.set_selection(body.persona, [b["id"] for b in service.list_bundles(body.persona)])
        msg += ("\nAll bundles are connected. Focus on these bundles and prefer their evidence: "
                + ", ".join(focus) + ". Use the other bundles only to close gaps.")
    elif body.mode != "only":
        raise HTTPException(400, {"error": "invalid_mode", "detail": body.mode})
    msg += ("\nMark every point you could not support from the bundles as a gap containing the words "
            "'Nicht dokumentiert' and name the bundle and contact person to ask.")
    if body.notes.strip():
        msg += "\n\nNotes from the sales colleague (emphasise, not evidence):\n" + body.notes.strip()
    proc = start_run(ws, msg, body.model)
    _RUNS[body.persona] = {"proc": proc, "started": time.time(), "model": body.model}
    log.log_access(body.persona, "ui:generate", query=body.skill)
    return {"persona": body.persona, **_run_status(body.persona)}


@app.get("/api/ui/run")
def run_status(persona: str):
    ws = _workspace(persona)
    tail = ""
    if (ws / "run.log").is_file():
        tail = (ws / "run.log").read_text(encoding="utf-8", errors="replace")[-4000:]
    return {"persona": persona, **_run_status(persona), "log_tail": tail, "outputs": _files(ws / "output")}


@app.get("/api/ui/outputs")
def outputs(persona: str):
    return _files(_workspace(persona) / "output")


@app.get("/api/outputs/{name}")
def output_file(name: str, persona: str):
    path = _safe_file(_workspace(persona) / "output", name)
    if not path.is_file():
        raise HTTPException(404, {"error": "not_found", "detail": name})
    if path.suffix == ".html":
        return HTMLResponse(path.read_text(encoding="utf-8"))
    return PlainTextResponse(path.read_text(encoding="utf-8"))


@app.post("/api/ui/run/stop")
def run_stop(persona: str):
    _persona_or_404(persona)
    run = _RUNS.get(persona)
    if not run or run["proc"].poll() is not None:
        raise HTTPException(409, {"error": "not_running", "detail": persona})
    run["proc"].kill()
    run["proc"].wait(timeout=10)
    run["stopped"] = True
    log.log_access(persona, "ui:stop_run")
    return {"persona": persona, **_run_status(persona)}


class OutputBody(BaseModel):
    persona: str
    content: str


@app.put("/api/outputs/{name}")
def save_output(name: str, body: OutputBody):
    path = _safe_file(_workspace(body.persona) / "output", name)
    if not path.is_file():
        raise HTTPException(404, {"error": "not_found", "detail": name})
    path.write_text(body.content, encoding="utf-8")
    log.log_access(body.persona, "ui:edit_output", query=name)
    return {"persona": body.persona, "file": name, "size": len(body.content.encode())}


@app.post("/api/ui/check")
def check(persona: str, file: str):
    p = _persona_or_404(persona)
    audience = "customer" if file.startswith("A.") else "internal"
    ws = _workspace(p)
    decomposition = ("01-decomposition.json" if audience == "customer"
                     and (ws / "output" / "01-decomposition.json").is_file() else "")
    return {"audience": audience,
            **output_check.check_workspace_output(p, file, audience=audience, decomposition=decomposition)}


@app.get("/api/ui/concept")
def concept(persona: str, ref: str):
    bundle, sep, cid = ref.partition(":")
    if not sep:
        raise HTTPException(400, {"error": "invalid_ref", "detail": ref})
    out = service.open_concept(_persona_or_404(persona), bundle, cid)
    if out.get("error"):
        raise HTTPException(404, {"error": "not_found", "detail": "In den gewählten Bundles nicht dokumentiert"})
    return out


@app.get("/api/account")
def account(persona: str, bundle: str):
    """Customer briefing: grouped index of the account bundle plus key concepts the persona may see."""
    p = _persona_or_404(persona)
    idx = service.get_bundle_index(p, bundle)
    if idx.get("error"):
        raise HTTPException(404, {"error": "not_found", "detail": "Bundle nicht verfügbar oder nicht verbunden"})
    sections, current = [], None
    for line in idx["index"].splitlines():
        if line.startswith("#"):
            current = {"title": line.lstrip("# ").strip(), "items": []}
            sections.append(current)
        elif line.startswith("* [") and current is not None:
            m = re.match(r"\* \[(.+?)\] `([^`]+)`(?: - (.*))?", line)
            if m:
                current["items"].append({"title": m.group(1), "ref": m.group(2), "description": m.group(3) or ""})
    key = {}
    for name in ("profile/company-profile", "relationship/customer-contacts-assessment"):
        c = service.open_concept(p, bundle, name)
        if not c.get("error"):
            key[name] = c
    return {"bundle": bundle, "sections": [s for s in sections if s["items"]], "key": key}


@app.get("/", include_in_schema=False)
def ui_index():
    return FileResponse(UI_DIR / "index.html")


@app.get("/api/health")
def health():
    indexer.ensure_fresh()
    at = get_kv(connect(), "indexed_at")
    return {"ok": True, "index_age": round(time.time() - float(at), 1) if at else None}


# ---------------------------------------------------------------- workspace, request, outputs, checks
# All bound to the persona's own workspace (input/ and output/ only). See workspace_files.py.


def _or_404(result):
    if isinstance(result, dict) and "error" in result:
        raise HTTPException(404, {"error": result["error"], "detail": result.get("detail")})
    return result


class PersonaBody(BaseModel):
    persona: str


class FileBody(BaseModel):
    persona: str
    file: str
    content: str


class RequestBody(BaseModel):
    persona: str
    name: str
    content: str


class CheckBody(BaseModel):
    persona: str
    file: str
    audience: str = "internal"
    decomposition: str = ""


@app.get("/api/workspace")
def get_workspace(persona: str = Query(...)):
    return wf.workspace_info(persona)


@app.post("/api/workspace")
def post_workspace(body: PersonaBody):
    return wf.create_workspace(body.persona)


@app.post("/api/request")
def post_request(body: RequestBody):
    return wf.upload_request(body.persona, body.name, body.content)


@app.get("/api/recommend")
def get_recommend(persona: str = Query(...), file: str = ""):
    return wf.recommend_bundles(persona, file)


@app.get("/api/requests")
def get_requests(persona: str = Query(...)):
    return wf.list_requests(persona)


@app.get("/api/request")
def get_request(persona: str = Query(...), file: str = Query(...)):
    return wf.read_request(persona, file)


@app.get("/api/outputs")
def get_outputs(persona: str = Query(...)):
    return wf.list_outputs(persona)


@app.get("/api/output")
def get_output(persona: str = Query(...), file: str = Query(...)):
    return wf.read_output(persona, file)


@app.put("/api/output")
def put_output(body: FileBody):
    return wf.write_output(body.persona, body.file, body.content)


@app.post("/api/check")
def post_check(body: CheckBody):
    return wf.check_output(body.persona, body.file, body.audience, body.decomposition)


@app.get("/api/decomposition")
def get_decomposition(persona: str = Query(...), file: str = "", request: str = ""):
    return wf.read_decomposition(persona, file, request)


@app.get("/api/run")
def get_run(persona: str = Query(...), check: bool = True):
    return wf.run_status(persona, check)


@app.get("/api/account-view")
def get_account_view(persona: str = Query(...), bundle: str = Query(...)):
    return _or_404(service.account_view(_persona_or_404(persona), bundle))


@app.get("/api/concept")
def get_concept(persona: str = Query(...), ref: str = Query(...)):
    return _or_404(service.concept_card(_persona_or_404(persona), ref))


@app.get("/api/search")
def get_search(persona: str = Query(...), q: str = Query(..., min_length=1), limit: int = Query(8, ge=1, le=50),
               bundles: str = ""):
    scope = [b for b in bundles.split(",") if b.strip()] or None
    return service.search(_persona_or_404(persona), q, limit, scope)
