"""Writes evidence/T1/search-quality.md: query -> top 5 + latency, against the live index.
Usage: cd solution && .venv/bin/python tests/t1_evidence.py [persona] [query ...]"""
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SOLUTION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOLUTION))

from server.pi_core import indexer, policy, service  # noqa: E402

DEFAULT_QUERIES = ["HANA cut-over fallback", "SEQ-Master", "outcome share", "3C.RISEPath",
                   "Who owns 3C.RISEPath?", "24/7 operations SLA", "fixed price deal desk approval"]


def main():
    persona = sys.argv[1] if len(sys.argv) > 1 else policy.list_personas()[0]["id"]
    queries = sys.argv[2:] or DEFAULT_QUERIES
    stats = indexer.reindex()
    lines = [f"# T1 search quality ({datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC)", "",
             f"Persona `{persona}` · {stats['bundles']} bundles · {stats['concepts']} concepts "
             f"(index.md/log.md excluded) · selection: all bundles", ""]
    summary = ["| Query | median ms | max ms |", "|---|---|---|"]
    for q in queries:
        service.search(persona, q)
        times = []
        for _ in range(10):
            t0 = time.perf_counter()
            r = service.search(persona, q)
            times.append((time.perf_counter() - t0) * 1000)
        summary.append(f"| {q} | {statistics.median(times):.1f} | {max(times):.1f} |")
        lines += [f"## `{q}`", "", "| # | ref | title | sensitivity |", "|---|---|---|---|"]
        for i, x in enumerate(r["results"][:5], 1):
            lines.append(f"| {i} | `{x['ref']}` | {x['title']} | {x['sensitivity']} |")
        lines.append("")
    out = SOLUTION / "evidence" / "T1" / "search-quality.md"
    out.write_text("\n".join(lines[:4] + ["## Latency (10 runs, warm)", ""] + summary + [""] + lines[4:]) + "\n")
    print(out.read_text())


if __name__ == "__main__":
    main()
