"""CLI: python -m server.cli index [--force] | add-bundle --id ... --path ... --group ..."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server.pi_core import indexer  # noqa: E402
from server.pi_core.config import bundles_yaml, load_bundles  # noqa: E402
from server.pi_core.workspace import launch_workspace, make_workspace  # noqa: E402


def cmd_index(args) -> None:
    print(json.dumps(indexer.reindex(force=args.force), indent=2))


def cmd_add_bundle(args) -> None:
    existing = {b.id for b in load_bundles()}
    if args.id in existing:
        sys.exit(f"bundle {args.id} already registered")
    lines = [f"  - id: {args.id}", f"    path: {args.path}", f"    group: {args.group}"]
    if args.account:
        lines.append(f"    account: {args.account}")
    if args.description:
        lines.append(f"    description: {json.dumps(args.description)}")
    text = bundles_yaml().read_text(encoding="utf-8")
    bundles_yaml().write_text(text.rstrip("\n") + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    load_bundles()  # validate
    print(f"registered {args.id}")
    if not args.no_index:
        print(json.dumps(indexer.reindex(), indent=2))


def cmd_make_workspace(args) -> None:
    try:
        workspace = make_workspace(args.persona)
        print(workspace, flush=True)
        if args.launch:
            sys.exit(launch_workspace(workspace))
    except ValueError as exc:
        sys.exit(str(exc))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m server.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("index", help="(re)index all registered bundles")
    p.add_argument("--force", action="store_true", help="reindex even unchanged bundles")
    p.set_defaults(fn=cmd_index)
    p = sub.add_parser("add-bundle", help="register a bundle in config/bundles.yaml and index it")
    p.add_argument("--id", required=True)
    p.add_argument("--path", required=True, help="relative to bundles_root or absolute")
    p.add_argument("--group", required=True)
    p.add_argument("--account")
    p.add_argument("--description")
    p.add_argument("--no-index", action="store_true")
    p.set_defaults(fn=cmd_add_bundle)
    p = sub.add_parser("make-workspace", help="generate an isolated OpenCode persona workspace")
    p.add_argument("persona")
    p.add_argument("--launch", action="store_true", help="also start OpenCode in standalone mode")
    p.set_defaults(fn=cmd_make_workspace)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
