"""Backend pieces for the skills: preferences (UI language), guard coverage and placeholders,
check_decomposition in the workspace and over MCP."""
import asyncio
import json
import os
import sys

import pytest
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from server.api import app
from server.pi_core import decomposition as dec
from server.pi_core import output_check, state, workspace
from test_mcp_stdio import SERVER, _payload
from test_rfp_decomposition import SYNTHETIC, perfect

c = TestClient(app)


@pytest.fixture(autouse=True)
def _reset_prefs():
    yield
    from server.pi_core.db import connect
    connect().execute("DELETE FROM preferences")


# ---------------------------------------------------------------- preferences


def test_preferences_default_and_roundtrip(indexed, roles):
    rules = state._preference_rules()
    p = roles["own"]
    r = c.get("/api/preferences", params={"persona": p}).json()
    assert r["language"] == rules["default_language"] and r["languages"] == rules["languages"]
    other = next(k for k in rules["languages"] if k != rules["default_language"])
    r = c.put("/api/preferences", json={"persona": p, "language": other})
    assert r.status_code == 200 and r.json()["language"] == other
    assert c.get("/api/preferences", params={"persona": p}).json()["language"] == other
    # preferences are per persona
    assert c.get("/api/preferences", params={"persona": roles["foreign"]}).json()["language"] != other


def test_preferences_rejects_unknown(indexed, roles):
    r = c.put("/api/preferences", json={"persona": roles["own"], "language": "zz"})
    assert r.status_code == 400 and r.json()["error"] == "unknown_language"
    assert c.get("/api/preferences", params={"persona": "nobody"}).status_code == 404


# ---------------------------------------------------------------- guard: coverage + placeholders


def _portfolio_ref(conn):
    b, i = conn.execute("SELECT bundle, id FROM concepts WHERE bundle LIKE 'portfolio/%' "
                        "AND sensitivity='internal' ORDER BY id LIMIT 1").fetchone()
    return f"{b}:{i}"


def test_coverage_and_placeholders(conn, roles):
    ref = _portfolio_ref(conn)
    doc = (f"<table><tr><td>Q1</td><td>Met, see {ref}</td></tr>\n"
           f"<tr><td>Q2</td><td>Partly met</td></tr>\n"
           f"<tr><td>Q10</td><td>{{{{position}}}} TODO</td></tr></table>")
    r = output_check.check_text(doc, source="A.html", audience="customer", persona_id=roles["own"],
                                requirements=["Q1", "Q2", "Q3", "Q10"])
    errors = [(e["type"], e.get("id")) for e in r["errors"]]
    assert ("uncovered_requirement", "Q3") in errors and ("uncovered_requirement", "Q1") not in errors
    assert [t for t, _ in errors].count("placeholder") == 2
    no_cite = {w["id"] for w in r["warnings"] if w["type"] == "requirement_without_citation"}
    assert no_cite == {"Q2", "Q10"}


def test_id_matching_is_exact(conn, roles):
    ref = _portfolio_ref(conn)
    r = output_check.check_text(f"Q10 answered, {ref}", audience="internal", persona_id=roles["own"],
                                requirements=["Q1"])
    assert [e["type"] for e in r["errors"]] == ["uncovered_requirement"]


# ---------------------------------------------------------------- workspace + MCP


@pytest.fixture
def ws_root(tmp_path, monkeypatch, roles):
    monkeypatch.setattr(workspace, "WORKSPACES_DIR", tmp_path)
    persona = workspace.workspace_path({"id": roles["own"], "workspace": roles["own"]})
    (persona / "output").mkdir(parents=True)
    (persona / "input").mkdir()
    return persona


def test_workspace_decomposition(ws_root, roles, conn):
    t = dec.parse_request(SYNTHETIC)
    (ws_root / "output" / "01-decomposition.json").write_text(json.dumps(perfect(t)), encoding="utf-8")
    free = output_check.check_workspace_decomposition(roles["own"], "")
    assert free["ok"] and free["request"] == "free text"
    (ws_root / "input" / "tender.md").write_text(SYNTHETIC, encoding="utf-8")
    r = output_check.check_workspace_decomposition(roles["own"], "01-decomposition.json")
    assert r["ok"] and r["request"] == "input/tender.md"
    (ws_root / "input" / "other.md").write_text("x", encoding="utf-8")
    assert output_check.check_workspace_decomposition(roles["own"], "")["error"] == "request_ambiguous"
    assert output_check.check_workspace_decomposition(roles["own"], "", "../secret.md")["error"] == "path_not_allowed"
    # check_output with the decomposition: all requirement IDs must be answered
    ref = _portfolio_ref(conn)
    (ws_root / "output" / "A.md").write_text(f"NFR-1 met ({ref}).", encoding="utf-8")
    out = output_check.check_workspace_output(roles["own"], "A.md", "customer", "01-decomposition.json")
    assert not out["ok"] and [e["id"] for e in out["files"][0]["errors"]] == ["NFR-2"]
    (ws_root / "output" / "bad.json").write_text("{", encoding="utf-8")
    assert output_check.check_workspace_output(roles["own"], "A.md", "customer", "bad.json")["error"] \
        == "decomposition_invalid"


def test_mcp_preferences_bound_to_workspace(indexed, roles):
    state.set_preferences(roles["own"], next(iter(state._preference_rules()["languages"])))

    async def run(persona):
        params = StdioServerParameters(command=sys.executable, args=[str(SERVER)],
                                       env={**os.environ, "PI_WORKSPACE": persona})
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tools = {t.name: t for t in (await s.list_tools()).tools}
                assert "persona" not in json.dumps(tools["get_preferences"].input_schema)
                return _payload(await s.call_tool("get_preferences", {}))

    own = asyncio.run(run(roles["own"]))
    assert own["language"] and own["user"]["team"] is not None
    from server.pi_core import policy
    assert own["user"]["name"] == policy.get_persona(roles["own"])["name"]
