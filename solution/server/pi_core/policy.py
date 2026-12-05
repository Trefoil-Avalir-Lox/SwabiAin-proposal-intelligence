"""Decide access using a trusted persona ID and indexed concept metadata."""

from collections.abc import Mapping
from dataclasses import dataclass
from threading import Lock

import yaml

from . import redact as _redact
from .config import CONFIG_DIR

_POLICY_PATH = CONFIG_DIR / "policy.yaml"
_LEVELS = {"public", "internal", "confidential"}
_BUNDLE_SCOPES = {"account", "own_account", "other_account", "portfolio"}


@dataclass(frozen=True)
class _Policy:
    signature: str
    personas: dict[str, dict]
    rules: list[dict]


_snapshot = _Policy("", {}, [])
_snapshot_lock = Lock()


def _refresh_policy() -> _Policy:
    global _snapshot
    with _snapshot_lock:
        try:
            file_stat = _POLICY_PATH.stat()
            stamp = f"{file_stat.st_mtime_ns}:{file_stat.st_size}"
            if stamp != _snapshot.signature:
                data = yaml.safe_load(_POLICY_PATH.read_text(encoding="utf-8")) or {}
                personas = {persona["id"]: persona for persona in data.get("personas", [])}
                _snapshot = _Policy(stamp, personas, data.get("rules", []))
        except FileNotFoundError:
            _snapshot = _Policy("missing", {}, [])
        return _snapshot


_refresh_policy()


def signature() -> str:
    """Refresh the loaded policy and identify it for the visibility cache."""
    return _refresh_policy().signature


def list_personas() -> list[dict]:
    return [persona.copy() for persona in _refresh_policy().personas.values()]


def get_persona(persona_id: str | None) -> dict | None:
    persona = _refresh_policy().personas.get(persona_id) if persona_id else None
    return persona.copy() if persona is not None else None


def _canonical_id(value: object) -> str | None:
    if not isinstance(value, str) or "\\" in value:
        return None
    normalized = value.casefold()
    parts = normalized.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        return None
    if normalized.endswith(".md") or parts[-1] in {"index", "log"}:
        return None
    return normalized


def _matches_path(concept_id: str, pattern: str) -> bool:
    pattern = pattern.casefold()
    if pattern.endswith("/"):
        return concept_id.startswith(pattern)
    return concept_id == pattern


def can_read(persona: str | None, concept: Mapping[str, object]) -> tuple[bool, str]:
    """Return a rule ID or stable denial reason without performing I/O.

    Pass the registered persona ID and canonical metadata from the index.
    Resolve aliases to their target concept before calling this function.
    """
    policy = _snapshot
    identity = policy.personas.get(persona) if persona is not None else None
    if identity is None:
        return False, "unknown_persona"

    concept_id = _canonical_id(concept.get("id"))
    bundle = concept.get("bundle")
    group = concept.get("group")
    account = concept.get("account")
    level = concept.get("sensitivity")
    if (
        concept_id is None
        or not isinstance(bundle, str)
        or not bundle
        or group not in ("account", "portfolio")
        or not isinstance(level, str)
        or level not in _LEVELS
    ):
        return False, "invalid_concept"

    scopes = {group}
    if group == "account":
        if not isinstance(account, str) or not account:
            return False, "invalid_concept"
        scopes.add("own_account" if identity["team"] == account else "other_account")

    subject = {"persona": persona, "role": identity["role"], "team": identity["team"]}
    for rule in policy.rules:
        selector = rule["bundle_match"]
        allowed_bundles = scopes if selector in _BUNDLE_SCOPES else {bundle}
        if selector not in allowed_bundles or level not in rule["levels"]:
            continue
        if any(
            key not in subject or subject[key] != value
            for key, value in rule.get("subject", {}).items()
        ):
            continue
        includes = rule.get("include_paths", ())
        excludes = rule.get("exclude_paths", ())
        if includes and not any(_matches_path(concept_id, pattern) for pattern in includes):
            continue
        if any(_matches_path(concept_id, pattern) for pattern in excludes):
            continue
        return True, rule["rule_id"]

    return False, "no_matching_rule"


def visible(persona: dict | None, concept_meta: dict) -> tuple[bool, str]:
    return can_read(persona.get("id") if persona else None, concept_meta)


def redact(persona: dict | None, concept: dict, visible_fn=visible) -> dict:
    return _redact.redact(persona, concept, visible_fn)
