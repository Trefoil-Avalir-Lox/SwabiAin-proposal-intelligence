"""Decide access using a trusted persona ID and indexed concept metadata."""

from collections.abc import Mapping
from pathlib import Path

import yaml


_POLICY_PATH = Path(__file__).resolve().parents[2] / "config" / "policy.yaml"
with _POLICY_PATH.open(encoding="utf-8") as policy_file:
    _POLICY = yaml.safe_load(policy_file)

PERSONAS = {persona["id"]: persona for persona in _POLICY["personas"]}
_RULES = _POLICY["rules"]
_LEVELS = {"public", "internal", "confidential"}
_BUNDLE_SCOPES = {"account", "own_account", "other_account", "portfolio"}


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


def can_read(persona: str, concept: Mapping[str, object]) -> tuple[bool, str]:
    """Return a rule ID or stable denial reason without performing I/O.

    Pass the registered persona ID and canonical metadata from the index.
    Resolve aliases to their target concept before calling this function.
    """
    identity = PERSONAS.get(persona)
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
    for rule in _RULES:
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
