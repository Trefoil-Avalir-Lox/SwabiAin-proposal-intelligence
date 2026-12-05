"""Query sanitizer and search over the current request's redacted FTS5 index."""
from __future__ import annotations

import re
import sqlite3

# Generic function words; dropped from the AND query only (they stay in the OR fallback).
STOPWORDS = frozenset("""
a an and are as at be but by can do does for from has have how i in into is it its me my of on or our
should so that the their them there these this to us was we what when where which who whom why will
with would you your
der die das den dem des ein eine einer eines und oder ist sind wie was wer wo welche welcher welches
für mit von zu zum zur im in auf an bei aus nach über unter unsere unser wir ich es sie
""".split())

TOKEN_RE = re.compile(r"\w(?:[\w]|[.\-/+&'’](?=\w))*", re.U)
WORD_RE = re.compile(r"\w+", re.U)
BM25 = "bm25(visible_fts, 10.0, 5.0, 3.0, 1.0)"


def _quote(s: str) -> str:
    return '"' + s.replace('"', '""') + '"'


def parse_terms(query: str) -> list[dict]:
    """Split a free-text query into terms. Compound tokens (SEQ-Master, 3C.RISEPath, S/4HANA)
    become phrases; hyphen compounds also match their joined spelling (cut-over ~ cutover)."""
    terms = []
    for tok in TOKEN_RE.findall(query or ""):
        parts = [p.lower() for p in WORD_RE.findall(tok)]
        if not parts:
            continue
        if len(parts) == 1:
            expr = _quote(parts[0])
        else:
            expr = _quote(" ".join(parts))
            if set(re.sub(r"\w", "", tok)) <= {"-"}:
                expr = f"({expr} OR {_quote(''.join(parts))})"
        terms.append({"text": tok, "parts": parts, "expr": expr,
                      "stop": len(parts) == 1 and parts[0] in STOPWORDS})
    return terms


def build_match(terms: list[dict], mode: str) -> str | None:
    if not terms:
        return None
    if mode == "and":
        use = [t for t in terms if not t["stop"]] or terms
        return " AND ".join(t["expr"] for t in use)
    return " OR ".join(t["expr"] for t in terms)


def _norm_words(s: str) -> str:
    return " ".join(w.lower() for w in WORD_RE.findall(s or ""))


def fts_search(conn: sqlite3.Connection, query: str, limit: int) -> list[sqlite3.Row]:
    """Ranked hits among the cids currently in temp.allowed.

    Candidates = AND matches ∪ OR matches (the OR fallback makes partial matches findable).
    Order: number of (non-stopword) query terms matched, then exact title match, then bm25.
    """
    terms = parse_terms(query)
    if not terms:
        return []
    sql = (
        f"SELECT c.cid, c.bundle, c.id, c.title, c.type, c.sensitivity, c.stale_after, c.description, "
        f"{BM25} AS score FROM temp.visible_fts "
        f"JOIN concepts c ON c.cid = visible_fts.rowid WHERE visible_fts MATCH ? ORDER BY score LIMIT ?"
    )
    cand: dict[int, sqlite3.Row] = {}
    modes = ("and",) if len(terms) == 1 else ("and", "or")
    for mode in modes:
        try:
            rows = conn.execute(sql, (build_match(terms, mode), max(50, limit * 6))).fetchall()
        except sqlite3.OperationalError:
            rows = []
        for r in rows:
            cand.setdefault(r["cid"], r)
    if not cand:
        return []

    # term coverage per candidate (counts only content words unless the query is all stopwords)
    counted = [t for t in terms if not t["stop"]] or terms
    coverage = dict.fromkeys(cand, 0)
    if len(counted) > 1:
        ids = ",".join(str(c) for c in cand)
        for t in counted:
            try:
                for (rid,) in conn.execute(
                    f"SELECT rowid FROM temp.visible_fts WHERE visible_fts MATCH ? AND rowid IN ({ids})",
                    (t["expr"],),
                ):
                    coverage[rid] += 1
            except sqlite3.OperationalError:
                pass
    qn = _norm_words(query)
    qn_content = " ".join(" ".join(t["parts"]) for t in counted)

    def key(r):
        tn = _norm_words(r["title"])
        exact = tn == qn or tn == qn_content
        return (-coverage[r["cid"]], not exact, r["score"])

    return sorted(cand.values(), key=key)[:limit]


def fts_all(conn: sqlite3.Connection, query: str) -> list[sqlite3.Row]:
    """All OR-matches among allowed cids (for bundle suggestions), ranked."""
    terms = parse_terms(query)
    if not terms:
        return []
    sql = (
        f"SELECT c.cid, c.bundle, c.id, c.title, c.description, {BM25} AS score "
        f"FROM temp.visible_fts JOIN concepts c ON c.cid = visible_fts.rowid "
        f"WHERE visible_fts MATCH ? ORDER BY score"
    )
    try:
        return conn.execute(sql, (build_match(terms, "or"),)).fetchall()
    except sqlite3.OperationalError:
        return []


def snippet(text: str, terms: list[dict], width: int = 220) -> str:
    """Window of plain text around the first query-term hit."""
    if not text:
        return ""
    low = text.lower()
    pos = -1
    for t in terms:
        if t["stop"]:
            continue
        for needle in (" ".join(t["parts"]), t["parts"][0][:max(4, len(t["parts"][0]) - 2)]):
            i = low.find(needle)
            if i >= 0 and (pos < 0 or i < pos):
                pos = i
                break
    if pos < 0:
        return text[:width].rstrip() + ("…" if len(text) > width else "")
    start = max(0, pos - width // 3)
    end = min(len(text), start + width)
    s = text[start:end].strip()
    return ("…" if start > 0 else "") + s + ("…" if end < len(text) else "")
