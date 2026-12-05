"""T1 acceptance: queries in the top 5, < 200 ms. The 'right' concept is located in the index by
metadata (brand / title) rather than hard-coded IDs, so data updates don't break the test."""
import json
import re
import statistics
import time

import pytest

from server.pi_core import service

LIMIT_MS = 200


def _norm(s):
    return " ".join(re.findall(r"\w+", (s or "").lower()))


def _concepts(conn):
    for b, cid, title, fm, body in conn.execute("SELECT bundle, id, title, frontmatter_json, body FROM concepts"):
        yield f"{b}:{cid}", title, json.loads(fm), body


def _top5(persona, q):
    return [x["ref"] for x in service.search(persona, q, limit=8)["results"][:5]]


def test_seq_master(conn, roles):
    target = {ref for ref, title, fm, _ in _concepts(conn) if _norm(title) == "seq master"}
    assert target
    assert target & set(_top5(roles["own"], "SEQ-Master"))


@pytest.mark.parametrize("query", ["3C.RISEPath", "outcome share"])
def test_portfolio_item_by_brand(conn, roles, query):
    key = _norm(query).replace(" ", "").replace("3c", "")
    target = {ref for ref, title, fm, _ in _concepts(conn)
              if fm.get("type") == "Portfolio Item" and key in _norm(fm.get("brand")).replace(" ", "")}
    assert target, query
    assert target & set(_top5(roles["own"], query)), query


def test_hana_cutover_fallback(conn, roles):
    """No concept contains all three words; every top-5 hit must cover at least two of them."""
    pats = [r"\bhana\b", r"\bcut-?over", r"\bfall-?back"]
    texts = {ref: (title + " " + body).lower() for ref, title, fm, body in _concepts(conn)}
    top = _top5(roles["own"], "HANA cut-over fallback")
    assert len(top) == 5
    for ref in top:
        assert sum(bool(re.search(p, texts[ref])) for p in pats) >= 2, ref


@pytest.mark.parametrize("query", ["HANA cut-over fallback", "SEQ-Master", "outcome share", "3C.RISEPath",
                                   "Who owns 3C.RISEPath?", "24/7 operations SLA restore", "fixed price"])
def test_latency_under_200ms(roles, query):
    p = roles["own"]
    service.search(p, query)  # warm caches
    times = []
    for _ in range(5):
        t0 = time.perf_counter()
        service.search(p, query)
        times.append((time.perf_counter() - t0) * 1000)
    assert max(times) < LIMIT_MS, (query, times)
    assert statistics.median(times) < LIMIT_MS / 2


def test_open_concept_latency(roles):
    t0 = time.perf_counter()
    for _ in range(20):
        service.open_concept(roles["own"], "portfolio/sap", "items/rise-path")
    assert (time.perf_counter() - t0) * 1000 / 20 < LIMIT_MS
