"""Target decomposition of a request (RfP) and check of the agent's decomposition file.

The *target* is read from the request's Markdown at check time, never hard-coded:
- tables whose first cell is a bold ID like **R1** / **NFR-3**  -> requirements (+ target column)
- tables whose first cell is a bold "**A. Title**"               -> lots (optional/mandatory)
- tables with a "weight" column                                   -> evaluation criteria
- the longest ordered list of bold items (>= 3)                   -> requested deliverables
- bullet items under a heading about commercial/pricing           -> commercial requirements
A free-text situation without such structure yields an empty target: then only the schema
of the agent's file is checked.

The agent's file (output/01-decomposition.json) follows SCHEMA_DOC (also quoted in the skill).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

SCHEMA_DOC = {
    "request": "file in input/ or 'free text'",
    "language": "language code of the request (customer documents use it)",
    "customer": "who asks",
    "summary": "what the customer wants, 2-3 sentences",
    "lots": [{"id": "A", "title": "...", "mandatory": True}],
    "requirements": [{"id": "R1", "title": "...", "text": "...", "target": "measurable target as written",
                      "lot": "A or null", "kind": "delivery|operations|commercial|security|other"}],
    "deliverables": [{"id": "D1", "title": "what the response must contain"}],
    "commercial": [{"id": "K1", "text": "..."}],
    "criteria": [{"name": "...", "weight": 30}],
    "out_of_scope": ["..."],
    "dependencies": ["..."],
    "open_questions": ["..."],
}
REQUIRED_KEYS = ("language", "summary", "requirements", "deliverables")

_REQ_ID = re.compile(r"^[A-Z]{1,4}-?\d{1,3}$")
_LOT = re.compile(r"^([A-Z])\.\s+(.+)$")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_NUM = re.compile(r"\d{4}-\d{2}-\d{2}|\d+(?:[.,]\d+)?")
_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"a", "an", "the", "and", "or", "of", "for", "with", "to", "in", "on", "our", "your", "we", "by", "per",
         "at", "least", "how", "one", "its"}


# ---------------------------------------------------------------- parsing the request


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _tables(text: str) -> list[list[list[str]]]:
    tables, cur = [], []
    for line in text.splitlines():
        if line.strip().startswith("|"):
            cur.append(_cells(line))
        elif cur:
            tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    out = []
    for t in tables:  # drop the |---| separator row
        out.append([r for r in t if not all(re.fullmatch(r":?-{2,}:?", c or "-") for c in r)])
    return out


def _plain(cell: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[*_`]", "", cell)).strip()


def numbers(text: str) -> list[str]:
    return [n.replace(",", ".") for n in _NUM.findall(text or "")]


def _keywords(text: str) -> set[str]:
    return {w for w in _WORD.findall((text or "").lower()) if w not in _STOP and len(w) > 2}


def parse_request(text: str) -> dict:
    """Target structure of a request; empty lists if the text has no such structure."""
    target = {"requirements": [], "lots": [], "criteria": [], "deliverables": [], "commercial": []}
    for table in _tables(text):
        if len(table) < 2:
            continue
        header = [_plain(c).lower() for c in table[0]]
        weight_col = next((i for i, h in enumerate(header) if "weight" in h), None)
        for row in table[1:]:
            if not row:
                continue
            first = row[0]
            bold = _BOLD.fullmatch(first.strip())
            if weight_col is not None and weight_col < len(row):
                m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", row[weight_col])
                if m:
                    target["criteria"].append({"name": _plain(first), "weight": float(m.group(1).replace(",", "."))})
                    continue
            if not bold:
                continue
            inner = bold.group(1).strip()
            if _REQ_ID.fullmatch(inner):
                target["requirements"].append({
                    "id": inner,
                    "title": _plain(_BOLD.search(row[1]).group(1)) if len(row) > 1 and _BOLD.search(row[1]) else
                    _plain(row[1]) if len(row) > 1 else "",
                    "target": _plain(row[-1]) if len(row) > 2 else "",
                })
            elif _LOT.match(inner):
                lid, title = _LOT.match(inner).groups()
                rest = " ".join(row[1:]).lower()
                target["lots"].append({"id": lid, "title": _plain(title),
                                       "mandatory": "optional" not in rest})

    # longest ordered list of bold items -> deliverables
    lists, cur = [], []
    for line in text.splitlines():
        m = re.match(r"^\s*\d+\.\s+\*\*(.+?)\*\*", line)
        if m:
            cur.append(_plain(m.group(1)))
        elif line.strip() and not line.startswith("   "):
            if cur:
                lists.append(cur)
            cur = []
    if cur:
        lists.append(cur)
    best = max(lists, key=len, default=[])
    if len(best) >= 3:
        target["deliverables"] = [{"title": t} for t in best]

    # bullets under a commercial / pricing heading
    section = None
    for line in text.splitlines():
        h = re.match(r"^#{1,6}\s+(.*)", line)
        if h:
            section = h.group(1).lower()
            continue
        if section and re.search(r"commercial|pricing|price", section):
            b = re.match(r"^\s*[-*]\s+(.+)", line)
            if b:
                target["commercial"].append({"text": _plain(b.group(1))})
    return target


# ---------------------------------------------------------------- checking the agent's file


def _fuzzy_match(want: str, candidates: list[str], threshold: float = 0.5) -> bool:
    k = _keywords(want)
    if not k:
        return True
    return any(len(k & _keywords(c)) / len(k) >= threshold for c in candidates)


def check(decomposition: dict, request_text: str | None = None) -> dict:
    """Compare the agent's decomposition with the target read from the request.

    Errors: missing parts the request asks for, wrong targets/weights, broken schema.
    Warnings: extra IDs, fuzzy title mismatches, free text without structure.
    """
    errors, warnings = [], []

    def err(t, detail, **kw):
        errors.append({"type": t, "detail": detail, **kw})

    def warn(t, detail, **kw):
        warnings.append({"type": t, "detail": detail, **kw})

    if not isinstance(decomposition, dict):
        err("schema", "The decomposition must be a JSON object.")
        return _result(errors, warnings, {})
    for key in REQUIRED_KEYS:
        if key not in decomposition:
            err("schema", f"Missing key '{key}'.", key=key)
    reqs = decomposition.get("requirements") or []
    if not isinstance(reqs, list) or not all(isinstance(r, dict) for r in reqs):
        err("schema", "'requirements' must be a list of objects.")
        reqs = []
    ids = [str(r.get("id", "")).strip() for r in reqs]
    for r, rid in zip(reqs, ids):
        if not rid:
            err("schema", "Every requirement needs an 'id'.", excerpt=str(r)[:80])
        if not (r.get("text") or r.get("title")):
            err("schema", f"Requirement {rid} needs 'text' or 'title'.", id=rid)
    dupes = sorted({i for i in ids if i and ids.count(i) > 1})
    if dupes:
        err("duplicate_id", f"Duplicate requirement IDs: {', '.join(dupes)}.", ids=dupes)
    if not reqs:
        err("schema", "No requirements extracted.")

    target = parse_request(request_text or "") if request_text else {}
    stats = {"target_requirements": len(target.get("requirements", [])), "requirements": len(reqs)}
    if not request_text or not any(target.values()):
        warn("no_structure", "No structured request to compare with: only the schema was checked.")
        return _result(errors, warnings, stats)

    by_id = {rid: r for rid, r in zip(ids, reqs)}
    want_ids = [r["id"] for r in target["requirements"]]
    for t in target["requirements"]:
        got = by_id.get(t["id"])
        if got is None:
            err("missing_requirement", f"{t['id']} ({t['title']}) is in the request but not in the decomposition.",
                id=t["id"])
            continue
        have = " ".join(str(got.get(k) or "") for k in ("target", "text", "title"))
        missing = [n for n in dict.fromkeys(numbers(t["target"])) if n not in numbers(have)]
        if missing:
            err("target_mismatch", f"{t['id']}: target values {', '.join(missing)} from the request are missing.",
                id=t["id"], expected=t["target"])
    extra = [i for i in ids if i and i not in want_ids and _REQ_ID.fullmatch(i)]
    if extra and want_ids:
        warn("extra_requirement", f"IDs not in the request: {', '.join(extra)}. Fine for implicit "
             "requirements; mark them as derived.", ids=extra)

    lots = {str(lot.get("id")): lot for lot in decomposition.get("lots") or [] if isinstance(lot, dict)}
    for t in target["lots"]:
        got = lots.get(t["id"])
        if got is None:
            err("missing_lot", f"Lot {t['id']} ({t['title']}) is missing.", id=t["id"])
        elif bool(got.get("mandatory", True)) != t["mandatory"]:
            err("lot_type", f"Lot {t['id']} is {'mandatory' if t['mandatory'] else 'optional'} in the request.",
                id=t["id"])

    dels = [str(d.get("title", d) if isinstance(d, dict) else d) for d in decomposition.get("deliverables") or []]
    if len(dels) < len(target["deliverables"]):
        err("missing_deliverables", f"The request asks for {len(target['deliverables'])} response parts, "
            f"the decomposition lists {len(dels)}.")
    for t in target["deliverables"]:
        if not _fuzzy_match(t["title"], dels):
            warn("deliverable_not_found", f"No deliverable matches '{t['title']}'.")

    crit = {str(c.get("name", "")): c for c in decomposition.get("criteria") or [] if isinstance(c, dict)}
    for t in target["criteria"]:
        name = next((n for n in crit if _fuzzy_match(t["name"], [n])), None)
        if name is None:
            err("missing_criterion", f"Evaluation criterion '{t['name']}' ({t['weight']:g}%) is missing.")
            continue
        try:
            w = float(str(crit[name].get("weight")).rstrip("%").replace(",", "."))
        except ValueError:
            w = None
        if w != t["weight"]:
            err("criterion_weight", f"'{t['name']}' has weight {t['weight']:g}% in the request.")

    com = [str(c.get("text", c) if isinstance(c, dict) else c) for c in decomposition.get("commercial") or []]
    if len(com) + sum(1 for r in reqs if r.get("kind") == "commercial") < len(target["commercial"]):
        warn("commercial_incomplete", f"The request has {len(target['commercial'])} commercial points; "
             "list each one under 'commercial'.")
    stats.update(lots=len(lots), deliverables=len(dels), criteria=len(crit))
    return _result(errors, warnings, stats)


def _result(errors, warnings, stats) -> dict:
    return {"ok": not errors, "stats": stats, "errors": errors, "warnings": warnings}


def requirement_ids(decomposition: dict) -> list[str]:
    return [str(r.get("id")).strip() for r in decomposition.get("requirements") or []
            if isinstance(r, dict) and str(r.get("id") or "").strip()]


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
