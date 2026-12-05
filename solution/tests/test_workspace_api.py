"""REST endpoints for the UI around the persona workspace: request upload, outputs, checks,
run progress, customer view and concept tooltips. Workspaces are created in a temp folder;
refs, IDs and names are read from the index and registry at test time."""
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.api import app
from server.pi_core import decomposition as dec
from server.pi_core import workspace, workspace_files
from server.pi_core.config import WORKSPACES_DIR, load_bundles

c = TestClient(app)
RFP = Path(__file__).resolve().parents[2] / "challenge" / "ferrostahl-rfp.md"
SKILL = WORKSPACES_DIR / "_template" / ".opencode" / "skills" / "bid-builder" / "SKILL.md"


@pytest.fixture
def ws_tmp(tmp_path, monkeypatch, indexed):
    shutil.copytree(WORKSPACES_DIR / "_template", tmp_path / "_template")
    monkeypatch.setattr(workspace, "WORKSPACES_DIR", tmp_path)
    return tmp_path


@pytest.fixture
def ws_own(ws_tmp, roles):
    assert c.post("/api/workspace", json={"persona": roles["own"]}).status_code == 200
    return ws_tmp / workspace.workspace_path({"id": roles["own"], "workspace": roles["own"]}).name


@pytest.fixture(scope="module")
def refs(conn, roles):
    portfolio = conn.execute("SELECT bundle || ':' || id FROM concepts WHERE bundle LIKE 'portfolio/%' "
                             "AND sensitivity='internal' ORDER BY bundle, id LIMIT 1").fetchone()[0]
    conf = conn.execute("SELECT bundle || ':' || id FROM concepts WHERE bundle=? AND sensitivity='confidential' "
                        "ORDER BY id LIMIT 1", (roles["bundle"],)).fetchone()[0]
    return {"portfolio": portfolio, "confidential": conf}


def _err(r, status, code):
    assert r.status_code == status, r.text
    body = r.json()
    assert set(body) == {"error", "detail"} and body["error"] == code, body


# ---------------------------------------------------------------- workspace


def test_workspace_create_and_info(ws_tmp, roles):
    before = c.get("/api/workspace", params={"persona": roles["own"]}).json()
    assert before["exists"] is False
    after = c.post("/api/workspace", json={"persona": roles["own"]}).json()
    assert after["exists"] is True and after["path"] in after["command"]
    _err(c.get("/api/workspace", params={"persona": "nobody"}), 404, "unknown_persona")


def test_endpoints_need_a_workspace(ws_tmp, roles):
    _err(c.get("/api/outputs", params={"persona": roles["own"]}), 404, "workspace_not_found")


# ---------------------------------------------------------------- request upload


def test_upload_request_preview_and_customer(ws_own, roles):
    content = RFP.read_text(encoding="utf-8")
    r = c.post("/api/request", json={"persona": roles["own"], "name": RFP.name, "content": content})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["file"] == f"input/{RFP.name}"
    assert body["preview"] == dec.parse_request(content) and body["preview"]["requirements"]
    account = {b.id: b.account for b in load_bundles() if b.account}
    assert body["customer_bundle_id"] in account
    assert account[body["customer_bundle_id"]].casefold() in content.casefold()
    assert (ws_own / "input" / RFP.name).read_text(encoding="utf-8") == content
    listed = c.get("/api/requests", params={"persona": roles["own"]}).json()
    assert [f["file"] for f in listed] == [f"input/{RFP.name}"]
    again = c.get("/api/request", params={"persona": roles["own"], "file": RFP.name}).json()
    assert again["content"] == content and again["customer_bundle_id"] == body["customer_bundle_id"]


def test_upload_errors(ws_own, roles):
    p = roles["own"]
    _err(c.post("/api/request", json={"persona": p, "name": "rfp.pdf", "content": "x"}), 400, "unsupported_file")
    _err(c.post("/api/request", json={"persona": p, "name": "rfp.md", "content": "  \n"}), 400, "empty_file")
    _err(c.post("/api/request", json={"persona": p, "name": "../rfp.md", "content": "x"}), 400, "path_not_allowed")
    r = c.post("/api/request", json={"persona": p, "name": "other.md", "content": "# Request\nWe need a new website."})
    assert r.status_code == 200
    assert r.json()["customer_bundle_id"] is None
    assert r.json()["warnings"][0]["type"] == "customer_not_recognized"


# ---------------------------------------------------------------- outputs


def test_output_roundtrip(ws_own, roles):
    p = roles["own"]
    r = c.put("/api/output", json={"persona": p, "file": "output/B.md", "content": "# Note\n"})
    assert r.status_code == 200 and r.json()["file"] == "output/B.md"
    assert c.get("/api/output", params={"persona": p, "file": "B.md"}).json()["content"] == "# Note\n"
    assert "output/B.md" in [f["file"] for f in c.get("/api/outputs", params={"persona": p}).json()]
    _err(c.get("/api/output", params={"persona": p, "file": "missing.md"}), 404, "not_found")


@pytest.mark.parametrize("bad", ["../opencode.json", "/etc/passwd", "output/../../opencode.json", "a/../../x.md"])
def test_output_read_path_escape(ws_own, roles, bad):
    _err(c.get("/api/output", params={"persona": roles["own"], "file": bad}), 400, "path_not_allowed")


def test_output_write_rules_and_symlink(ws_own, roles):
    p = roles["own"]
    _err(c.put("/api/output", json={"persona": p, "file": "sub/x.md", "content": "x"}), 400, "path_not_allowed")
    _err(c.put("/api/output", json={"persona": p, "file": "x.exe", "content": "x"}), 400, "unsupported_file")
    (ws_own / "output" / "link.md").symlink_to(ws_own / "opencode.json")
    _err(c.get("/api/output", params={"persona": p, "file": "link.md"}), 400, "path_not_allowed")
    _err(c.put("/api/output", json={"persona": p, "file": "link.md", "content": "x"}), 400, "path_not_allowed")
    assert json.loads((ws_own / "opencode.json").read_text())  # untouched


def test_check_endpoint(ws_own, roles, refs):
    p = roles["own"]
    c.put("/api/output", json={"persona": p, "file": "A.html",
                               "content": f"<p>Offer [{refs['portfolio']}] and [{refs['confidential']}]</p>"})
    r = c.post("/api/check", json={"persona": p, "file": "A.html", "audience": "customer"})
    assert r.status_code == 200
    f = r.json()["files"][0]
    assert not f["ok"] and [e["type"] for e in f["errors"]] == ["sensitivity_not_allowed"]
    _err(c.post("/api/check", json={"persona": p, "file": "nope.md", "audience": "internal"}), 404, "not_found")
    _err(c.post("/api/check", json={"persona": p, "file": "../x.md", "audience": "internal"}), 400,
         "path_not_allowed")


# ---------------------------------------------------------------- run progress + decomposition


def test_run_status_follows_step_files(ws_own, roles, refs):
    p = roles["own"]
    cfg = workspace_files.load_steps()
    start = c.get("/api/run", params={"persona": p}).json()
    assert start["progress"] == 0 and not any(s["done"] for s in start["steps"])
    plan = {"language": "en", "summary": "x", "requirements": [{"id": "R1", "title": "t", "text": "t"}],
            "deliverables": [{"id": "D1", "title": "x"}]}
    docs = {d["file"] for d in cfg["documents"]}
    for s in cfg["steps"]:
        if s.get("file") and s["file"] not in docs:
            content = json.dumps(plan) if s["file"].endswith(".json") else "# done\n"
            c.put("/api/output", json={"persona": p, "file": s["file"], "content": content})
    mid = c.get("/api/run", params={"persona": p}).json()
    assert 0 < mid["progress"] < 1 and not any(d["exists"] for d in mid["documents"])
    for d in cfg["documents"]:
        c.put("/api/output", json={"persona": p, "file": d["file"], "content": f"R1 is met [{refs['portfolio']}]\n"})
    end = c.get("/api/run", params={"persona": p}).json()
    assert all(d["ok"] for d in end["documents"]), end["documents"]
    assert end["progress"] == 1 and all(s["done"] for s in end["steps"])

    d = c.get("/api/decomposition", params={"persona": p}).json()
    assert d["decomposition"] == plan and "ok" in d["check"]


def test_run_steps_match_bid_builder_skill():
    if not SKILL.is_file():
        pytest.skip("no bid-builder skill")
    text = SKILL.read_text(encoding="utf-8")
    cfg = workspace_files.load_steps()
    for f in [s["file"] for s in cfg["steps"] if s.get("file")] + [d["file"] for d in cfg["documents"]]:
        assert f in text, f"{f} from config/run_steps.yaml is not written by the bid-builder skill"


# ---------------------------------------------------------------- customer view + concepts + search


def test_account_view_respects_policy(indexed, conn, roles):
    own = c.get("/api/account-view", params={"persona": roles["own"], "bundle": roles["bundle"]}).json()
    foreign = c.get("/api/account-view", params={"persona": roles["foreign"], "bundle": roles["bundle"]}).json()
    items = lambda v: [i for s in v["sections"] for i in s["items"]]  # noqa: E731
    total = conn.execute("SELECT COUNT(*) FROM concepts WHERE bundle=?", (roles["bundle"],)).fetchone()[0]
    assert len(items(own)) == total
    assert any(i["sensitivity"] == "confidential" for i in items(own))
    assert items(foreign) and len(items(foreign)) < total
    assert not any(i["sensitivity"] == "confidential" for i in items(foreign))
    hidden_titles = {t for (t,) in conn.execute(
        "SELECT title FROM concepts WHERE bundle=? AND sensitivity='confidential'", (roles["bundle"],))}
    assert not hidden_titles & {i["title"] for i in items(foreign)}
    portfolio = next(b.id for b in load_bundles() if b.group == "portfolio")
    _err(c.get("/api/account-view", params={"persona": roles["own"], "bundle": portfolio}), 404, "not_found")


def test_concept_card_and_hidden(indexed, roles, refs):
    card = c.get("/api/concept", params={"persona": roles["own"], "ref": refs["portfolio"]}).json()
    assert card["ref"] == refs["portfolio"] and card["sensitivity"] == "internal" and card["title"]
    hidden = c.get("/api/concept", params={"persona": roles["foreign"], "ref": refs["confidential"]})
    missing = c.get("/api/concept", params={"persona": roles["foreign"], "ref": refs["confidential"] + "-zz"})
    assert hidden.status_code == missing.status_code == 404 and hidden.json() == missing.json()


def test_search_endpoint(indexed, roles, refs):
    title = c.get("/api/concept", params={"persona": roles["own"], "ref": refs["portfolio"]}).json()["title"]
    r = c.get("/api/search", params={"persona": roles["own"], "q": title, "limit": 5}).json()
    assert refs["portfolio"] in [x["ref"] for x in r["results"]]


# ---------------------------------------------------------------- prompt 3 additions


def test_request_meta_title_deadline(ws_own, roles):
    content = RFP.read_text(encoding="utf-8")
    body = c.post("/api/request", json={"persona": roles["own"], "name": RFP.name, "content": content}).json()
    assert body["title"] and body["title"] in content
    assert body["deadline"] and body["deadline"] in content
    assert any(body["deadline"] in f["value"] for f in body["facts"])
    generic = workspace_files.request_meta(
        "# Ausschreibung X\n\n| | |\n|---|---|\n| Abgabefrist | 31.01.2027, 12 Uhr |\n| Ort | Musterstadt |\n")
    assert generic["title"] == "Ausschreibung X" and generic["deadline"] == "31.01.2027"
    assert workspace_files.request_meta("Just text, no structure.")["deadline"] is None


def test_recommend_bundles_for_request(ws_own, ws_tmp, roles):
    content = RFP.read_text(encoding="utf-8")
    _err(c.get("/api/recommend", params={"persona": roles["own"]}), 404, "not_found")
    c.post("/api/request", json={"persona": roles["own"], "name": RFP.name, "content": content})
    r = c.get("/api/recommend", params={"persona": roles["own"]}).json()
    ids = {req["id"] for req in dec.parse_request(content)["requirements"]}
    rec = [b for b in r["bundles"] if b["recommended"]]
    assert r["customer_bundle_id"] in {b["bundle_id"] for b in rec}
    assert all(b["reasons"] for b in rec) and len(rec) >= 4
    assert all(set(b["covered_requirements"]) <= ids for b in r["bundles"])
    # foreign persona: every example shown is something it may open
    c.post("/api/workspace", json={"persona": roles["foreign"]})
    c.post("/api/request", json={"persona": roles["foreign"], "name": RFP.name, "content": content})
    other = c.get("/api/recommend", params={"persona": roles["foreign"]}).json()
    for b in other["bundles"]:
        for ex in b["examples"]:
            assert c.get("/api/concept", params={"persona": roles["foreign"], "ref": ex["ref"]}).status_code == 200


def test_bundle_contacts_per_persona(indexed, roles):
    own = {b["id"]: b for b in c.get("/api/bundles", params={"persona": roles["own"]}).json()}
    foreign = {b["id"]: b for b in c.get("/api/bundles", params={"persona": roles["foreign"]}).json()}
    assert own[roles["bundle"]]["contacts"] and all(x["name"] for x in own[roles["bundle"]]["contacts"])
    assert foreign[roles["bundle"]]["contacts"] == []  # team concept not visible to the other account team
    portfolio = next(b for b in own.values() if b["group"] == "portfolio" and b["contacts"])
    assert portfolio["owner_lead"].startswith(portfolio["contacts"][0]["name"])
