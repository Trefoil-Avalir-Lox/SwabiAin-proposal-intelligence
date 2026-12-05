"""Target decomposition of a request (Soll-Zerlegung) and the check of the agent's decomposition.

The target is read from the example RfP at test time; expected IDs, targets and weights are never
written into this file. Synthetic requests cover the parser rules and the free-text case.
"""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from server.pi_core import decomposition as dec

SOLUTION = Path(__file__).resolve().parents[1]
CLI = SOLUTION / "tests" / "check_decomposition.py"
CHALLENGE = SOLUTION.parent / "challenge"


def _requests():
    files = [p for p in sorted(CHALLENGE.glob("*.md")) if p.name.lower() != "readme.md"]
    return [p for p in files if dec.parse_request(p.read_text(encoding="utf-8"))["requirements"]]


@pytest.fixture(scope="module", params=_requests() or [None], ids=lambda p: p.name if p else "none")
def request_file(request):
    if request.param is None:
        pytest.skip("no structured request in challenge/")
    return request.param


@pytest.fixture(scope="module")
def target(request_file):
    return dec.parse_request(request_file.read_text(encoding="utf-8"))


def perfect(target):
    """A decomposition that takes over everything the target asks for."""
    return {
        "request": "input/rfp.md", "language": "en", "customer": "x", "summary": "x",
        "lots": [{"id": lot["id"], "title": lot["title"], "mandatory": lot["mandatory"]} for lot in target["lots"]],
        "requirements": [{"id": r["id"], "title": r["title"], "text": r["title"], "target": r["target"]}
                         for r in target["requirements"]],
        "deliverables": [{"id": f"D{i}", "title": d["title"]} for i, d in enumerate(target["deliverables"], 1)],
        "commercial": [{"id": f"K{i}", "text": c["text"]} for i, c in enumerate(target["commercial"], 1)],
        "criteria": [{"name": c["name"], "weight": c["weight"]} for c in target["criteria"]],
    }


def _types(r):
    return [e["type"] for e in r["errors"]]


# ---------------------------------------------------------------- parsing the example request


def test_target_read_from_request(request_file, target):
    text = request_file.read_text(encoding="utf-8")
    ids = [r["id"] for r in target["requirements"]]
    assert len(ids) == len(set(ids)) >= 3
    assert all(f"**{i}**" in text for i in ids)
    assert all(r["title"] and r["target"] for r in target["requirements"])
    assert sum(bool(dec.numbers(r["target"])) for r in target["requirements"]) >= len(ids) // 2


def test_lots_criteria_deliverables_commercial(target):
    assert target["lots"] and len({lot["id"] for lot in target["lots"]}) == len(target["lots"])
    if target["criteria"]:
        assert abs(sum(c["weight"] for c in target["criteria"]) - 100) < 0.01
    assert len(target["deliverables"]) >= 3
    assert target["commercial"]


# ---------------------------------------------------------------- checking a decomposition


def test_perfect_decomposition_passes(target, request_file):
    r = dec.check(perfect(target), request_file.read_text(encoding="utf-8"))
    assert r["ok"], r["errors"]
    assert r["stats"]["requirements"] == r["stats"]["target_requirements"]


def test_missing_requirement(target, request_file):
    d = perfect(target)
    dropped = d["requirements"].pop()
    r = dec.check(d, request_file.read_text(encoding="utf-8"))
    assert _types(r) == ["missing_requirement"] and r["errors"][0]["id"] == dropped["id"]


def test_changed_target_value(target, request_file):
    d = perfect(target)
    req = next(x for x in d["requirements"] if dec.numbers(x["target"]))
    n = dec.numbers(req["target"])[0]
    req["target"] = req["target"].replace(n, n + "9", 1)
    req["text"] = req["title"] = "changed"
    r = dec.check(d, request_file.read_text(encoding="utf-8"))
    assert "target_mismatch" in _types(r)
    assert next(e for e in r["errors"] if e["type"] == "target_mismatch")["id"] == req["id"]


def test_lot_and_criteria_errors(target, request_file):
    text = request_file.read_text(encoding="utf-8")
    d = perfect(target)
    d["lots"][0]["mandatory"] = not d["lots"][0]["mandatory"]
    d["lots"].pop()
    if d["criteria"]:
        d["criteria"][0]["weight"] += 5
    types = _types(dec.check(d, text))
    assert "lot_type" in types and "missing_lot" in types
    assert ("criterion_weight" in types) == bool(target["criteria"])


def test_too_few_deliverables(target, request_file):
    d = perfect(target)
    d["deliverables"] = d["deliverables"][:1]
    assert "missing_deliverables" in _types(dec.check(d, request_file.read_text(encoding="utf-8")))


def test_schema_errors():
    r = dec.check({"requirements": [{"id": "X1", "text": "a"}, {"id": "X1", "text": "b"}, {"title": "c"}]})
    types = _types(r)
    assert types.count("schema") >= 3 and "duplicate_id" in types
    assert not dec.check([])["ok"]


# ---------------------------------------------------------------- synthetic and free-text requests


SYNTHETIC = """# Tender

| Lot | Content | Type |
|---|---|---|
| **A. Build** | build it | Mandatory |
| **B. Extras** | maybe | Optional |

| ID | Requirement | Target |
|---|---|---|
| **NFR-1** | **Fast.** pages load fast | p95 below 300 ms |
| **NFR-2** | **Safe.** | ISO 27001 by 2027-01-31 |

## Commercial terms
- Fixed price per lot.

## Response
1. **Summary** of the offer
2. **Plan** per lot
3. **Price sheet**

| Criterion | Weight |
|---|---|
| Quality | 60% |
| Price | 40 % |
"""


def test_synthetic_request_rules():
    t = dec.parse_request(SYNTHETIC)
    assert [r["id"] for r in t["requirements"]] == ["NFR-1", "NFR-2"]
    assert t["requirements"][0]["title"] == "Fast." and t["requirements"][1]["target"].endswith("2027-01-31")
    assert [(lot["id"], lot["mandatory"]) for lot in t["lots"]] == [("A", True), ("B", False)]
    assert [c["weight"] for c in t["criteria"]] == [60, 40]
    assert len(t["deliverables"]) == 3 and len(t["commercial"]) == 1
    d = perfect(t)
    assert dec.check(d, SYNTHETIC)["ok"]
    d2 = copy.deepcopy(d)
    d2["requirements"][1]["target"] = "ISO 27001 by end of January"
    assert _types(dec.check(d2, SYNTHETIC)) == ["target_mismatch"]


def test_free_text_situation_checks_schema_only():
    situation = "A group runs three ERP systems and needs predictable cost and round-the-clock operations."
    assert not any(dec.parse_request(situation).values())
    d = {"language": "en", "summary": situation, "deliverables": [{"id": "D1", "title": "Recommendation"}],
         "requirements": [{"id": "S1", "text": "Consolidate ERP systems"}]}
    r = dec.check(d, situation)
    assert r["ok"] and [w["type"] for w in r["warnings"]] == ["no_structure"]


# ---------------------------------------------------------------- CLI


def test_cli(tmp_path, target, request_file):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(perfect(target)), encoding="utf-8")
    bad = tmp_path / "bad.json"
    d = perfect(target)
    d["requirements"] = d["requirements"][1:]
    bad.write_text(json.dumps(d), encoding="utf-8")
    run = lambda *a: subprocess.run([sys.executable, str(CLI), *map(str, a)],  # noqa: E731
                                    capture_output=True, text=True, timeout=60)
    assert run(good, "--request", request_file).returncode == 0
    r = run(bad, "--request", request_file, "--json")
    assert r.returncode == 1 and json.loads(r.stdout)["errors"][0]["type"] == "missing_requirement"
    assert run(tmp_path / "missing.json").returncode == 2
