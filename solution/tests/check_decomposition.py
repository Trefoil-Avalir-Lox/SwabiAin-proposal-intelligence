"""Compare an agent's decomposition with the target read from the request (RfP).

Usage (from solution/):
  .venv/bin/python tests/check_decomposition.py <decomposition.json> [--request <rfp.md>] [--json]
Without --request only the format is checked (free-text situation).
Exit code 0 = ok, 1 = errors found, 2 = bad arguments.
"""
import argparse
import json
import sys
from pathlib import Path

SOLUTION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOLUTION))

from server.pi_core import decomposition  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="check_decomposition.py", description=__doc__.splitlines()[0])
    ap.add_argument("decomposition", type=Path, help="the agent's 01-decomposition.json")
    ap.add_argument("--request", type=Path, help="the customer's request (Markdown)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    a = ap.parse_args(argv)
    try:
        plan = decomposition.load(a.decomposition)
        request = a.request.read_text(encoding="utf-8") if a.request else None
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    r = decomposition.check(plan, request)
    if a.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
    else:
        print(f"{'OK  ' if r['ok'] else 'FAIL'} {a.decomposition}  " +
              " ".join(f"{k}={v}" for k, v in r["stats"].items()))
        for e in r["errors"]:
            print(f"  [error] {e['type']}: {e['detail']}")
        for w in r["warnings"]:
            print(f"  [warn]  {w['type']}: {w['detail']}")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
