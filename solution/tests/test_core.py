"""Indexer + search + open_concept + links (T1 basics). Expectations are derived from the index."""
import json
import re
from pathlib import Path

import pytest

from server.pi_core import md, service, state
from server.pi_core.config import load_bundles
from server.pi_core.indexer import iter_bundle_files

WEIRD = ['"unbalanced', "AND OR NOT", "NEAR(", "*", "col:umn", "a-", "../../etc/passwd", "", "   ", "S/4HANA?!"]


def test_all_bundles_indexed(indexed, conn):
    reg = load_bundles()
    assert indexed["bundles"] == len(reg) >= 9
    got = {r[0] for r in conn.execute("SELECT DISTINCT bundle FROM concepts")}
    assert got == {b.id for b in reg}


def test_reserved_files_are_not_concepts(conn):
    for b in load_bundles():
        files = [p for p in iter_bundle_files(b.path) if p.name not in ("index.md", "log.md")]
        n = conn.execute("SELECT COUNT(*) FROM concepts WHERE bundle=?", (b.id,)).fetchone()[0]
        assert n == len(files), b.id
    bad = conn.execute("SELECT COUNT(*) FROM concepts WHERE id='index' OR id LIKE '%/index' "
                       "OR id='log' OR id LIKE '%/log'").fetchone()[0]
    assert bad == 0


def test_concept_id_is_path_without_md(conn):
    bundle_paths = {bundle.id: bundle.path for bundle in load_bundles()}
    for bundle, cid, path in conn.execute("SELECT bundle, id, path FROM concepts LIMIT 50"):
        assert Path(path).relative_to(bundle_paths[bundle]).as_posix() == cid + ".md"


def test_all_internal_links_resolved(conn):
    """Every relative .md link in a body resolves to a concept (directly or via alias)."""
    ids = {(b, i) for b, i in conn.execute("SELECT bundle, id FROM concepts")}
    al = {(b, a) for b, a in conn.execute("SELECT bundle, alias FROM aliases")}
    unresolved = []
    for b, i, body in conn.execute("SELECT bundle, id, body FROM concepts"):
        for m in md.LINK_RE.finditer(body):
            r = md.resolve_target(i, m.group(2))
            if r and r[0] == "concept" and (b, r[1]) not in ids and (b, r[1].lower()) not in al:
                unresolved.append((b, i, m.group(2)))
    assert not unresolved, unresolved[:5]


@pytest.mark.parametrize("q", WEIRD)
def test_query_sanitizer_never_crashes(indexed, roles, q):
    r = service.search(roles["own"], q)
    assert isinstance(r["results"], list)


def _first_persona_seeing_everything(roles):
    return roles["own"]


def test_open_concept_by_id_and_ref_forms(conn, roles):
    p = roles["own"]
    b, cid = conn.execute("SELECT bundle, id FROM concepts WHERE bundle LIKE 'portfolio/%' LIMIT 1").fetchone()
    for bundle, ref in [(b, cid), (b, cid + ".md"), (None, f"{b}:{cid}"), (None, f"{b}/{cid}"),
                        (b.split("/")[-1], cid)]:
        r = service.open_concept(p, bundle, ref)
        assert r.get("id") == cid, (bundle, ref, r)
        assert r["body"] and r["frontmatter"]["title"]


def test_open_concept_resolves_aliases(conn, roles):
    p = roles["own"]
    rows = conn.execute("SELECT bundle, alias, id FROM aliases WHERE bundle=? ORDER BY alias",
                        (roles["bundle"],)).fetchall()
    assert rows, "expected aliases in account bundle"
    for b, alias, cid in rows[:25]:
        r = service.open_concept(p, b, alias)
        assert r.get("id") == cid, (alias, r)
        assert r.get("resolved_from")
    # original frontmatter spelling (with .md / title form) also works
    fm_aliases = []
    for b, cid, fm in conn.execute("SELECT bundle, id, frontmatter_json FROM concepts WHERE bundle=?",
                                   (roles["bundle"],)):
        for a in json.loads(fm).get("aliases") or []:
            fm_aliases.append((b, str(a), cid))
    for b, a, cid in fm_aliases[:25]:
        assert service.open_concept(p, b, a).get("id") == cid, a


def test_open_unknown_concept(roles):
    r = service.open_concept(roles["own"], "portfolio/sap", "items/does-not-exist")
    assert r["error"] == "not_found"


def test_get_links_outgoing_and_incoming(conn, roles):
    p = roles["own"]
    b, src, dst = conn.execute(
        "SELECT l.bundle, l.src, l.dst FROM links l JOIN concepts c ON c.bundle=l.bundle AND c.id=l.dst "
        "WHERE l.bundle LIKE 'portfolio/%' LIMIT 1").fetchone()
    out = service.get_links(p, b, src)
    assert dst in {x["id"] for x in out["outgoing"]}
    inc = service.get_links(p, b, dst)
    assert src in {x["id"] for x in inc["incoming"]}
    for x in out["outgoing"] + out["incoming"]:
        assert service.open_concept(p, b, x["id"]).get("id") == x["id"]


def test_bundle_index_lists_only_concepts_and_folders(roles):
    p = roles["own"]
    r = service.get_bundle_index(p, "portfolio/sap")
    refs = re.findall(r"`(portfolio/sap:[^`]+)`", r["index"])
    assert refs
    for ref in refs:
        assert "error" not in service.open_concept(p, None, ref)
    assert "items" in service.get_bundle_index(p, "portfolio/sap", "items")["folder"]


def test_selection_limits_everything(roles):
    p = roles["own"]
    state.set_selection(p, ["portfolio/cloud"])
    r = service.search(p, "migration platform operations", limit=20)
    assert r["results"] and all(x["bundle"] == "portfolio/cloud" for x in r["results"])
    assert service.open_concept(p, "portfolio/sap", "items/rise-path")["error"] == "not_found"
    assert service.get_bundle_index(p, "portfolio/sap")["error"] == "not_found"
    # change selection -> next call sees it
    service.select_bundles(p, ["sap"], mode="add")
    assert service.open_concept(p, "portfolio/sap", "items/rise-path")["id"] == "items/rise-path"
    service.select_bundles(p, [], mode="replace")
    assert service.search(p, "migration")["results"] == []


def test_unknown_persona_sees_nothing(indexed):
    assert service.search("no-such-persona", "SAP")["results"] == []
    assert service.open_concept(None, "portfolio/sap", "items/rise-path")["error"] == "not_found"


def test_policy_filter_before_ranking(conn, roles):
    """Foreign persona: hidden concepts never appear, even when searched by their exact title."""
    hidden = conn.execute("SELECT bundle, id, title FROM concepts WHERE bundle=? AND sensitivity='confidential' "
                          "ORDER BY id LIMIT 40", (roles["bundle"],)).fetchall()
    assert hidden
    hidden_refs = {f"{b}:{i}" for b, i, _ in hidden}
    for b, i, title in hidden:
        res = service.search(roles["foreign"], title, limit=20)["results"]
        assert not hidden_refs & {x["ref"] for x in res}, title
        denied = service.open_concept(roles["foreign"], b, i)
        assert denied == service.open_concept(roles["foreign"], b, i + "-nonexistent")


def test_redaction_removes_links_to_hidden(conn, roles):
    rows = conn.execute(
        "SELECT l.src, l.target, d.title FROM links l "
        "JOIN concepts s ON s.bundle=l.bundle AND s.id=l.src JOIN concepts d ON d.bundle=l.bundle AND d.id=l.dst "
        "WHERE l.bundle=? AND s.sensitivity!='confidential' AND d.sensitivity='confidential' LIMIT 10",
        (roles["bundle"],)).fetchall()
    assert rows
    for src, target, title in rows:
        r = service.open_concept(roles["foreign"], roles["bundle"], src)
        if "error" in r:
            continue  # stricter real policy may hide the source too
        assert target not in r["body"]
        full = service.open_concept(roles["own"], roles["bundle"], src)
        assert target in full["body"]
