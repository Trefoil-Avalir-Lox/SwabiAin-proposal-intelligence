"""Check finished outputs for invented sources, wrong sensitivity and copied confidential text.

Usage (from solution/):
  .venv/bin/python tests/check_output.py <file|folder> [--audience customer|internal]
                                         [--persona ID] [--allow FILE ...] [--json]
                                         [--decomposition output/01-decomposition.json]
Exit code 0 = all files ok, 1 = errors found, 2 = bad arguments.
Operator tool: hidden concepts are named in the report (the MCP tool never does that).
"""
import argparse
import json
import sys
from pathlib import Path

SOLUTION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOLUTION))

from server.pi_core import decomposition, output_check  # noqa: E402


def main(argv=None) -> int:
    rules = output_check.load_rules()
    ap = argparse.ArgumentParser(prog="check_output.py", description=__doc__.splitlines()[0])
    ap.add_argument("path", type=Path, help="output file or folder")
    ap.add_argument("--audience", choices=sorted(rules.get("audiences") or {}),
                    default=rules.get("default_audience"), help="who will read the document")
    ap.add_argument("--persona", help="also flag sources this persona may not see")
    ap.add_argument("--allow", type=Path, action="append", default=[],
                    help="text that may be quoted freely (e.g. the RfP); repeatable")
    ap.add_argument("--decomposition", type=Path,
                    help="agent's decomposition JSON: every requirement ID must be answered")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    a = ap.parse_args(argv)
    try:
        allow = [output_check.visible_text(p.read_text(encoding="utf-8"), p.suffix.lower() in (".html", ".htm"))
                 for p in a.allow]
        requirements = None
        if a.decomposition:
            requirements = decomposition.requirement_ids(decomposition.load(a.decomposition))
        reports = output_check.check_path(a.path, audience=a.audience, persona_id=a.persona,
                                          reveal_hidden=True, allow_texts=allow, requirements=requirements)
    except (output_check.OutputCheckError, OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(reports, indent=2, ensure_ascii=False))
    else:
        for r in reports:
            status = "OK  " if r["ok"] else "FAIL"
            print(f"{status} {r['file']}  audience={r['audience']} persona={r['persona'] or '-'} "
                  f"citations={r['citations']} errors={len(r['errors'])}")
            for e in r["errors"] + r["warnings"]:
                ref = e.get("ref") or ", ".join(e.get("refs", []))
                ref = ref or e.get("id", "")
                loc = f"{r['file']}:{e['line']}" if "line" in e else r["file"]
                print(f"  {loc} [{e['type']}] {ref} {('“' + e['excerpt'] + '”') if 'excerpt' in e else ''}".rstrip())
                print(f"      {e['detail']}")
    return 0 if all(r["ok"] for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
