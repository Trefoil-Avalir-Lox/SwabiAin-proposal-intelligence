"""check_output: core logic, CLI and MCP path rules. Fixture documents are built from the index
at test time (no concept IDs or passages hard-coded)."""
import asyncio
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from server.pi_core import md, output_check, workspace
from test_mcp_stdio import SERVER, _payload

CLI = Path(__file__).resolve().parent / "check_output.py"


# ---------------------------------------------------------------- fixtures from the index


@pytest.fixture(scope="session")
def data(conn, roles):
    def one(sql, *args):
        row = conn.execute(sql, args).fetchone()
        assert row, sql
        return row

    portfolio = conn.execute("SELECT bundle, id FROM concepts WHERE bundle LIKE 'portfolio/%' "
                             "AND sensitivity='internal' ORDER BY bundle, id LIMIT 2").fetchall()
    conf = one("SELECT bundle, id, title, body FROM concepts WHERE bundle=? AND sensitivity='confidential' "
               "ORDER BY length(body) DESC LIMIT 1", roles["bundle"])
    alias = one("SELECT bundle, alias, id FROM aliases WHERE bundle=? AND alias LIKE '%/%' ORDER BY alias LIMIT 1",
                roles["bundle"])
    return {"portfolio": [f"{b}:{i}" for b, i in portfolio], "conf": conf, "alias": alias}


def _passage(conf_row, roles):
    """A 25-word passage of a confidential body that the checker attributes to it."""
    words = re.findall(r"\w+", md.plain_text(conf_row["body"]))
    for start in range(0, max(1, len(words) - 25), 25):
        text = " ".join(words[start:start + 25])
        r = output_check.check_text(text, audience="customer", persona_id=roles["own"])
        if any(e["type"] == "copied_confidential" for e in r["errors"]):
            return text
    pytest.fail("no attributable passage in the longest confidential concept")


def _html(*paragraphs):
    return "<!doctype html><html><body>" + "".join(f"<p>{p}</p>" for p in paragraphs) + "</body></html>"


def _types(report):
    return [e["type"] for e in report["errors"]]


# ---------------------------------------------------------------- core


def test_clean_file(data, roles):
    a, b = data["portfolio"]
    doc = _html("Our offer combines two documented services.", f"Sources: {a}, {b}.")
    r = output_check.check_text(doc, source="A.html", audience="customer", persona_id=roles["own"])
    assert r["ok"] and r["citations"] == 2 and r["errors"] == []


def test_alias_citation_resolves(data, roles):
    b, alias, cid = data["alias"]
    r = output_check.check_text(f"See {b}:{alias}.", audience="internal", persona_id=roles["own"])
    assert r["ok"], r
    assert r["warnings"][0]["type"] == "alias" and r["warnings"][0]["ref"] == f"{b}:{cid}"


def test_invented_source(data, roles):
    a = data["portfolio"][0]
    bundle = a.split(":")[0]
    group = bundle.split("/")[0]
    doc = f"Fine {a}. Invented {bundle}:items/zz-not-in-index and {group}/zz-no-bundle:items/x."
    r = output_check.check_text(doc, audience="internal", persona_id=roles["own"])
    assert _types(r) == ["invented_source", "invented_source"]
    assert r["citations"] == 3 and r["errors"][0]["line"] == 1


def test_confidential_citation_in_customer_doc(data, roles):
    conf = data["conf"]
    ref = f"{conf['bundle']}:{conf['id']}"
    doc = _html("Background", f"Source: {ref}")
    customer = output_check.check_text(doc, source="A.html", audience="customer", persona_id=roles["own"])
    assert _types(customer) == ["sensitivity_not_allowed"] and customer["errors"][0]["ref"] == ref
    internal = output_check.check_text(doc, source="B.html", audience="internal", persona_id=roles["own"])
    assert internal["ok"]


def test_copied_confidential_passage(data, roles):
    passage = _passage(data["conf"], roles)
    ref = f"{data['conf']['bundle']}:{data['conf']['id']}"
    doc = _html("Intro in our own words.", passage)
    r = output_check.check_text(doc, source="A.html", audience="customer", persona_id=roles["own"])
    err = next(e for e in r["errors"] if e["type"] == "copied_confidential")
    assert ref in err["refs"] and err["words"] >= 8 and err["excerpt"].split()[0] in passage
    # the same text is fine in an internal note of the owning team, or when it is user input
    assert output_check.check_text(doc, audience="internal", persona_id=roles["own"])["ok"]
    allowed = output_check.check_text(doc, audience="customer", persona_id=roles["own"], allow_texts=[passage])
    assert "copied_confidential" not in _types(allowed)


def test_short_overlap_is_not_a_copy(data, roles):
    words = _passage(data["conf"], roles).split()[:7]
    r = output_check.check_text(" ".join(words), audience="customer", persona_id=roles["own"])
    assert "copied_confidential" not in _types(r)


def test_hidden_concept_for_foreign_persona(data, roles):
    conf = data["conf"]
    hidden_ref = f"{conf['bundle']}:{conf['id']}"
    invented_ref = f"{conf['bundle']}:{conf['id']}-zz-missing"
    passage = _passage(conf, roles)
    doc = f"A {hidden_ref}\nB {invented_ref}\n{passage}\n"
    r = output_check.check_text(doc, audience="internal", persona_id=roles["foreign"], reveal_hidden=False)
    hidden_err, invented_err, copied = r["errors"]
    strip = lambda e: {k: v for k, v in e.items() if k not in ("line", "excerpt")}  # noqa: E731
    assert strip(hidden_err) == strip(invented_err) and hidden_err["type"] == "invented_source"
    assert copied["type"] == "copied_hidden" and "refs" not in copied
    dumped = json.dumps(r, ensure_ascii=False)
    assert conf["title"] not in dumped and dumped.count(conf["id"]) == 2  # only where the user typed it
    # operator mode (CLI) names the concept
    rev = output_check.check_text(doc, audience="internal", persona_id=roles["foreign"], reveal_hidden=True)
    assert _types(rev)[0] == "hidden_source" and rev["errors"][0]["ref"] == hidden_ref


def test_unknown_audience_rejected(roles):
    with pytest.raises(output_check.OutputCheckError):
        output_check.check_text("x", audience="press", persona_id=roles["own"])


# ---------------------------------------------------------------- MCP workspace entry point


@pytest.fixture
def ws_root(tmp_path, monkeypatch, roles):
    monkeypatch.setattr(workspace, "WORKSPACES_DIR", tmp_path)
    persona = output_check.ws.workspace_path({"id": roles["foreign"], "workspace": roles["foreign"]})
    (persona / "output").mkdir(parents=True)
    (persona / "input").mkdir()
    (tmp_path / "secret.md").write_text("outside")
    return persona


@pytest.mark.parametrize("bad", ["../opencode.json", "/etc/passwd", "output/../../secret.md",
                                 "sub/../../secret.md", "..", "C:/x.md", "..\\secret.md"])
def test_path_escape_rejected(ws_root, roles, bad):
    r = output_check.check_workspace_output(roles["foreign"], bad, "internal")
    assert r == {"error": "path_not_allowed", "detail": "Only files inside output/ of this workspace can be checked."}


def test_symlink_out_of_output_rejected(ws_root, roles):
    (ws_root / "output" / "link.md").symlink_to(ws_root.parent / "secret.md")
    assert output_check.check_workspace_output(roles["foreign"], "link.md", "internal")["error"] == "path_not_allowed"


def test_workspace_file_checked(ws_root, roles, data):
    a = data["portfolio"][0]
    conf = data["conf"]
    (ws_root / "output" / "A.html").write_text(_html(f"Offer based on {a}."))
    (ws_root / "output" / "B.md").write_text(f"Note citing {conf['bundle']}:{conf['id']}.")
    ok = output_check.check_workspace_output(roles["foreign"], "output/A.html", "customer")
    assert ok["ok"] and ok["files"][0]["file"] == "output/A.html"
    both = output_check.check_workspace_output(roles["foreign"], "", "internal")
    assert not both["ok"] and [f["file"] for f in both["files"]] == ["output/A.html", "output/B.md"]
    assert both["files"][1]["errors"][0]["type"] == "invented_source"
    assert output_check.check_workspace_output(roles["foreign"], "missing.md", "internal")["error"] == "not_found"


def test_input_files_may_be_quoted(ws_root, roles, data):
    passage = _passage(data["conf"], roles)
    (ws_root / "output" / "A.md").write_text(passage)
    assert not output_check.check_workspace_output(roles["foreign"], "A.md", "internal")["ok"]
    (ws_root / "input" / "rfp.md").write_text(passage)
    assert output_check.check_workspace_output(roles["foreign"], "A.md", "internal")["ok"]


# ---------------------------------------------------------------- CLI + MCP surface


def _cli(*args):
    return subprocess.run([sys.executable, str(CLI), *map(str, args)], capture_output=True, text=True,
                          env=os.environ, timeout=120)


def test_cli_exit_codes(tmp_path, data, roles):
    clean = tmp_path / "A.html"
    clean.write_text(_html(f"Based on {data['portfolio'][0]}."))
    bad = tmp_path / "B.md"
    bad.write_text(f"Cites {data['conf']['bundle']}:{data['conf']['id']}.")
    assert _cli(clean, "--audience", "customer").returncode == 0
    r = _cli(bad, "--audience", "customer", "--json")
    assert r.returncode == 1 and json.loads(r.stdout)[0]["errors"][0]["type"] == "sensitivity_not_allowed"
    folder = _cli(tmp_path, "--persona", roles["foreign"])
    assert folder.returncode == 1 and "hidden_source" in folder.stdout and "OK   " in folder.stdout
    assert _cli(clean, "--audience", "press").returncode == 2
    assert _cli(tmp_path / "missing.md").returncode == 2


def test_mcp_tool_listed_and_path_guarded(indexed, roles):
    async def run():
        params = StdioServerParameters(command=sys.executable, args=[str(SERVER)],
                                       env={**os.environ, "PI_WORKSPACE": roles["foreign"]})
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tools = {t.name: t for t in (await s.list_tools()).tools}
                assert set(tools["check_output"].input_schema["properties"]) == {"file", "audience", "decomposition"}
                return _payload(await s.call_tool("check_output", {"file": "../../config/policy.yaml"}))

    assert asyncio.run(run())["error"] == "path_not_allowed"
