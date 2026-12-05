"""REST contract (PLAN §3.1)."""
import pytest
import yaml
from fastapi.testclient import TestClient

from server.api import app
from server.pi_core import policy
from server.pi_core.config import load_bundles

c = TestClient(app)
CARD = {"id", "group", "title", "description", "owner_team", "size_visible", "last_update", "stale_count", "selected"}


def test_personas(indexed):
    r = c.get("/api/personas")
    assert r.status_code == 200
    for p in r.json():
        assert {"id", "name", "role", "team", "workspace_path"} <= set(p)


def test_bundles_contract(indexed, roles):
    r = c.get("/api/bundles", params={"persona": roles["own"]})
    assert r.status_code == 200
    cards = r.json()
    assert len(cards) == len(load_bundles()) >= 9
    for card in cards:
        assert CARD <= set(card)
        assert card["size_visible"] > 0 and card["selected"] is True
        assert card["description"] and card["last_update"]


def test_size_is_per_persona(indexed, roles):
    own = {b["id"]: b["size_visible"] for b in c.get("/api/bundles", params={"persona": roles["own"]}).json()}
    foreign = {b["id"]: b["size_visible"] for b in c.get("/api/bundles", params={"persona": roles["foreign"]}).json()}
    assert foreign[roles["bundle"]] < own[roles["bundle"]]


def test_foreign_account_card_counts_only_public_and_internal_glossary(conn, roles):
    bundle = roles["bundle"]
    expected = conn.execute(
        "SELECT COUNT(*) FROM concepts WHERE bundle = ? AND "
        "(sensitivity = 'public' OR (sensitivity = 'internal' AND id LIKE 'glossary/%'))",
        (bundle,),
    ).fetchone()[0]
    response = c.get("/api/bundles", params={"persona": roles["foreign"]})
    assert response.status_code == 200
    card = next(card for card in response.json() if card["id"] == bundle)
    assert card["size_visible"] == expected


def test_policy_change_invalidates_cached_rest_visibility(indexed, roles, tmp_path, monkeypatch):
    config = yaml.safe_load(policy._POLICY_PATH.read_text(encoding="utf-8"))
    path = tmp_path / "policy.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    monkeypatch.setattr(policy, "_POLICY_PATH", path)
    persona = {"persona": roles["foreign"]}

    before = c.get("/api/bundles", params=persona).json()
    before_card = next(card for card in before if card["id"] == roles["bundle"])
    assert before_card["size_visible"] > 0

    config["rules"] = []
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    after = c.get("/api/bundles", params=persona).json()
    after_card = next(card for card in after if card["id"] == roles["bundle"])
    assert after_card["size_visible"] == 0


def test_suggest(indexed, roles):
    r = c.get("/api/suggest", params={"persona": roles["own"], "q": "S/4HANA transformation"})
    assert r.status_code == 200
    res = r.json()
    assert res and {"bundle_id", "hits", "top"} <= set(res[0])
    assert {"id", "title", "snippet"} <= set(res[0]["top"][0])


def test_selection_roundtrip(indexed, roles):
    p = roles["own"]
    r = c.put("/api/selection", json={"persona": p, "bundles": ["portfolio/cloud"]})
    assert r.status_code == 200 and r.json()["bundles"] == ["portfolio/cloud"]
    sel = {b["id"]: b["selected"] for b in c.get("/api/bundles", params={"persona": p}).json()}
    assert sel["portfolio/cloud"] and not sel["portfolio/sap"]
    bad = c.put("/api/selection", json={"persona": p, "bundles": ["nope/x"]})
    assert bad.status_code == 400 and bad.json()["error"] == "unknown_bundle"


def test_errors_use_error_format(indexed):
    r = c.get("/api/bundles", params={"persona": "nobody"})
    assert r.status_code == 404 and set(r.json()) == {"error", "detail"}
    r = c.get("/api/bundles")
    assert r.status_code == 422 and set(r.json()) == {"error", "detail"}


def test_reindex_health_log(indexed, roles):
    assert c.post("/api/reindex").status_code == 422
    persona = {"persona": roles["foreign"]}
    r = c.post("/api/reindex", params=persona).json()
    cards = c.get("/api/bundles", params=persona).json()
    assert r["bundles"] == len(cards) >= 9 and "ms" in r
    assert r["concepts"] == sum(card["size_visible"] for card in cards) < indexed["concepts"]
    h = c.get("/api/health").json()
    assert h["ok"] and h["index_age"] is not None
    c.get("/api/bundles", params={"persona": roles["own"]})
    rows = c.get("/api/log", params={"persona": roles["own"]}).json()
    assert rows and {"ts", "persona", "tool", "decision", "reason"} <= set(rows[0])
    assert c.get("/api/log").status_code == 422
    assert c.get("/api/log", params={"persona": "nobody"}).status_code == 404
    csv = c.get("/api/log", params={"persona": roles["own"], "format": "csv"})
    assert csv.status_code == 200 and csv.text.startswith("ts,persona,tool")


def test_cors_localhost(indexed):
    r = c.options("/api/personas", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
    r = c.options("/api/personas", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in r.headers
