"""REST facade for the UI (contract: PLAN.md §3.1).

Run:  cd solution && .venv/bin/uvicorn server.api:app --host 127.0.0.1 --port 8000
`persona` here is the UI's simulated login; the MCP server takes it from PI_WORKSPACE only.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI, HTTPException, Query, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse, PlainTextResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402
from starlette.exceptions import HTTPException as StarletteHTTPException  # noqa: E402

from server.pi_core import indexer, log, policy, service, state  # noqa: E402
from server.pi_core import workspace_files as wf  # noqa: E402
from server.pi_core.db import connect, get_kv  # noqa: E402
from server.pi_core.workspace import workspace_path  # noqa: E402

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
