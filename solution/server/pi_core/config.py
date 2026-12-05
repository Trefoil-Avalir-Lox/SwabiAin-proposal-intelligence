"""Paths and bundle registry (bundles.yaml). Everything configurable is data."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

SOLUTION_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = Path(os.environ.get("PI_CONFIG_DIR", SOLUTION_DIR / "config"))
BUNDLES_YAML = CONFIG_DIR / "bundles.yaml"
WORKSPACES_DIR = SOLUTION_DIR / "workspaces"


def bundles_yaml() -> Path:
    """Registry file; PI_BUNDLES_YAML overrides (read on every call)."""
    return Path(os.environ.get("PI_BUNDLES_YAML", BUNDLES_YAML))


def db_path() -> Path:
    return Path(os.environ.get("PI_DB", SOLUTION_DIR / "data" / "pi.db"))


@dataclass(frozen=True)
class Bundle:
    id: str
    path: Path  # absolute
    group: str
    account: str | None = None
    title: str | None = None
    description: str | None = None
    owner_team: str | None = None
    extra: dict = field(default_factory=dict, compare=False, hash=False)


def load_bundles(yaml_path: Path | None = None) -> list[Bundle]:
    yaml_path = Path(yaml_path or bundles_yaml())
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    root = (yaml_path.parent / data.get("bundles_root", ".")).resolve()
    out: list[Bundle] = []
    seen: set[str] = set()
    for e in data.get("bundles") or []:
        bid = str(e["id"]).strip("/")
        if bid in seen:
            raise ValueError(f"duplicate bundle id in {yaml_path}: {bid}")
        seen.add(bid)
        p = Path(e.get("path", bid))
        p = p if p.is_absolute() else (root / p).resolve()
        known = {"id", "path", "group", "account", "title", "description", "owner_team"}
        out.append(
            Bundle(
                id=bid,
                path=p,
                group=str(e.get("group") or bid.split("/")[0]),
                account=e.get("account"),
                title=e.get("title"),
                description=e.get("description"),
                owner_team=e.get("owner_team"),
                extra={k: v for k, v in e.items() if k not in known},
            )
        )
    return out


def bundles_by_id() -> dict[str, Bundle]:
    return {b.id: b for b in load_bundles()}
