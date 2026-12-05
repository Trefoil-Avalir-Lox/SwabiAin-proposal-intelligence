"""Writes evidence/T1/search-quality.md: query -> top 5 + latency, against the live index.

Two runs: (1) all registered bundles selected, (2) "Portfolio-only": every bundle with
group == portfolio in bundles.yaml selected, no accounts.

Isolation: the script points PI_DB at a throwaway database in a temp folder and indexes the
bundles there. Selections it sets and the access-log entries of its searches never touch the
live database used by the UI and the MCP server. Hand-written observations in evidence/T1/portfolio-only-notes.md are
included verbatim (the script never writes that file).

Usage: cd solution && .venv/bin/python tests/t1_evidence.py [persona] [query ...]
"""
import os
import shutil
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

SOLUTION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOLUTION))
_EVIDENCE_DIR = Path(tempfile.mkdtemp(prefix="pi-evidence-"))
os.environ["PI_DB"] = str(_EVIDENCE_DIR / "evidence.db")  # before any DB access

from server.pi_core import indexer, policy, service, state  # noqa: E402
from server.pi_core.config import load_bundles  # noqa: E402

DEFAULT_QUERIES = ["HANA cut-over fallback", "SEQ-Master", "outcome share", "3C.RISEPath",
                   "Who owns 3C.RISEPath?", "24/7 operations SLA", "fixed price deal desk approval"]
PORTFOLIO_QUERIES = ["fixed price milestones", "24/7 SAP operations", "regression test automation",
                     "knowledge transfer", "outcome-based pricing", "HANA migration reference"]
OUT_DIR = SOLUTION / "evidence" / "T1"
NOTES = OUT_DIR / "portfolio-only-notes.md"


def run(persona: str, queries: list[str], bundles: list[str]) -> tuple[list[str], list[str]]:
    summary = ["| Query | median ms | max ms |", "|---|---|---|"]
    details: list[str] = []
    state.set_selection(persona, bundles)  # isolated evidence DB only
    for q in queries:
        service.search(persona, q)  # warm-up
        times = []
        for _ in range(10):
            t0 = time.perf_counter()
            r = service.search(persona, q)
            times.append((time.perf_counter() - t0) * 1000)
        summary.append(f"| {q} | {statistics.median(times):.1f} | {max(times):.1f} |")
        details += [f"### `{q}`", "", "| # | ref | title | sensitivity |", "|---|---|---|---|"]
        for i, x in enumerate(r["results"][:5], 1):
            details.append(f"| {i} | `{x['ref']}` | {x['title']} | {x['sensitivity']} |")
        if not r["results"]:
            details.append("| – | *no results* | | |")
        details.append("")
    return summary, details


def main():
    persona = sys.argv[1] if len(sys.argv) > 1 else policy.list_personas()[0]["id"]
    queries = sys.argv[2:] or DEFAULT_QUERIES
    stats = indexer.reindex(force=True)
    registry = load_bundles()
    all_ids = [b.id for b in registry]
    portfolio_ids = [b.id for b in registry if b.group == "portfolio"]

    s_all, d_all = run(persona, queries, all_ids)
    s_pf, d_pf = run(persona, PORTFOLIO_QUERIES, portfolio_ids)

    lines = [
        f"# T1 search quality ({datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC)", "",
        f"Persona `{persona}` · {stats['bundles']} bundles · {stats['concepts']} concepts "
        f"(index.md/log.md excluded). Latency = full `search` tool call (policy, selection, "
        f"ranking, redacted snippets), 10 warm runs.", "",
        "## All bundles selected", "",
        "### Latency", "", *s_all, "", *d_all,
        "## Portfolio-only", "",
        f"Selection: {', '.join(f'`{b}`' for b in portfolio_ids)} (no account bundles).", "",
        "### Latency", "", *s_pf, "", *d_pf,
    ]
    if NOTES.exists():
        lines += ["### Notes on result quality", "", NOTES.read_text(encoding="utf-8").strip(), ""]
    out = OUT_DIR / "search-quality.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(_EVIDENCE_DIR, ignore_errors=True)
