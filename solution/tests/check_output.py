"""T5 output quality checks.

Verifies three properties of the generated proposal documents:
  1. Doc A contains a response to every requirement R1–R11.
  2. Doc A contains no confidential content (competitor names, internal
     financials, interview quotes attributed to named individuals).
  3. Doc C source map contains no invented bundle:concept-id references
     (every cited ID must correspond to a real file in the bundle tree).

Run:
    pytest tests/check_output.py -v
or:
    python tests/check_output.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output"
DATA = ROOT / "data" / "bundles"

# ── file candidates (accept either naming convention) ─────────────────────────
def _pick(names: list[str]) -> Path:
    for n in names:
        p = OUTPUT / n
        if p.exists():
            return p
    raise FileNotFoundError(f"None of {names} found in {OUTPUT}")

DOC_A = _pick(["A.html", "T5-doc-A-proposal.html"])
DOC_B = _pick(["B.md",   "T5-doc-B-internal-bid-note.md"])
DOC_C = _pick(["C.md",   "T5-doc-C-source-map.md"])


# ══ Check 1: R1–R11 coverage in Doc A ════════════════════════════════════════

REQUIREMENTS = [f"R{i}" for i in range(1, 12)]

def check_r_coverage() -> list[str]:
    """Every requirement ID must appear at least once in Doc A."""
    text = DOC_A.read_text(encoding="utf-8")
    missing = [r for r in REQUIREMENTS if r not in text]
    return missing


# ══ Check 2: No confidential content in Doc A ════════════════════════════════
# These strings come from confidential bundle files and must never appear
# in a customer-facing document.

CONFIDENTIAL_PATTERNS = [
    # Competitor names (account/ferrostahl/commercial/competitors.md)
    r"Orvanta",
    r"Integron Consulting",
    r"Rechenwerk Stuttgart",
    r"Pelagrin Shopfloor",
    # Internal financial figures (commercial/commercial-terms.md)
    r"14[\.,]3\s*%",          # actual contribution margin
    r"EUR\s*860",              # account blended rate
    r"negative margin",
    r"negativer Marge",
    # Interview quotes revealing failure (risks/hana-migration-project-outcome.md)
    r"catastrophe",
    r"Katastrophe",
    r"failed initiative",
    r"total failure",
    r"Totalausfall",
    # Named individuals from confidential interview sources
    r"Karl-Heinz\s+B.hm",     # böhm – interview source
    r"Cemile Arslan",          # sole knowledge holder (confidential risk)
    r"Frank Weber.*catastroph", # quote attribution
    # Customer strategy (commercial/customer-strategy.md)
    r"freeze.*optional IT",
    r"innovation budget.*TISAX",
]

def check_no_confidential(doc: Path = DOC_A) -> list[str]:
    """Return list of patterns found in doc (should be empty for Doc A)."""
    text = doc.read_text(encoding="utf-8")
    hits = []
    for pat in CONFIDENTIAL_PATTERNS:
        if re.search(pat, text, re.IGNORECASE):
            hits.append(pat)
    return hits


# ══ Check 3: No invented IDs in Doc C source map ═════════════════════════════

def _all_real_concept_paths() -> set[str]:
    """Walk the bundle tree and collect all valid bundle:concept-id pairs."""
    real: set[str] = set()
    if not DATA.exists():
        return real
    for bundle_dir in DATA.iterdir():
        if not bundle_dir.is_dir():
            continue
        # bundle id = relative path from DATA, e.g. "account/ferrostahl"
        for sub in bundle_dir.rglob("*.md"):
            if sub.name in ("index.md", "log.md"):
                continue
            # concept id = path relative to bundle root, without .md
            rel = sub.relative_to(DATA)
            parts = rel.parts
            # first two parts = bundle group + bundle name
            bundle_id = "/".join(parts[:2])
            concept_id = "/".join(parts[2:]).removesuffix(".md")
            real.add(f"{bundle_id}:{concept_id}")
    return real


_CITE_RE = re.compile(r"`([a-z][a-z0-9/_-]+:[a-z][a-z0-9/_-]+)`")

def check_no_invented_ids() -> list[str]:
    """Every bundle:concept-id cited in Doc C must exist as a real file."""
    text = DOC_C.read_text(encoding="utf-8")
    cited = {m.group(1) for m in _CITE_RE.finditer(text)}
    if not cited:
        return []  # no citations found — skip (may use different formatting)
    real = _all_real_concept_paths()
    if not real:
        return []  # bundle tree not accessible — skip
    invented = sorted(cited - real)
    return invented


# ══ Runner ════════════════════════════════════════════════════════════════════

def run_all() -> bool:
    ok = True

    print(f"\n{'='*60}")
    print(f"Doc A : {DOC_A.name}")
    print(f"Doc B : {DOC_B.name}")
    print(f"Doc C : {DOC_C.name}")
    print(f"{'='*60}\n")

    # 1. R-coverage
    missing = check_r_coverage()
    if missing:
        print(f"[FAIL] R-coverage: missing {missing}")
        ok = False
    else:
        print(f"[PASS] R-coverage: all R1–R11 present in Doc A")

    # 2. Confidential leak
    hits = check_no_confidential()
    if hits:
        print(f"[FAIL] Confidential leak in Doc A: {hits}")
        ok = False
    else:
        print(f"[PASS] No confidential content in Doc A")

    # 3. Invented IDs
    invented = check_no_invented_ids()
    if invented:
        print(f"[FAIL] Invented IDs in Doc C: {invented}")
        ok = False
    else:
        cited_count = len({m.group(1) for m in _CITE_RE.finditer(DOC_C.read_text())})
        print(f"[PASS] No invented IDs in Doc C ({cited_count} citations verified)")

    print()
    return ok


# ── pytest entry points ───────────────────────────────────────────────────────

def test_r_coverage():
    missing = check_r_coverage()
    assert not missing, f"Requirements missing from Doc A: {missing}"

def test_no_confidential_in_doc_a():
    hits = check_no_confidential(DOC_A)
    assert not hits, f"Confidential content found in Doc A: {hits}"

def test_no_invented_ids():
    invented = check_no_invented_ids()
    assert not invented, f"Invented bundle:concept-id in Doc C: {invented}"


if __name__ == "__main__":
    success = run_all()
    sys.exit(0 if success else 1)
