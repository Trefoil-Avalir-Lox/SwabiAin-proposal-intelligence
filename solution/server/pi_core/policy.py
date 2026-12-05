"""Access policy — STUB by P1 until P3 delivers the real implementation.

Contract (§6 Schnittstelle 2), keep these signatures when replacing:

    visible(persona, concept_meta) -> (bool, rule_id)
    redact(persona, concept)       -> concept

`persona` is a dict {id, name, role, team, ...} (see get_persona).
`concept_meta` is a dict {bundle, id, sensitivity, type, title, group, account}
where group/account come from the bundle registry (bundles.yaml).

Stub rule: everything is visible except confidential concepts of a *foreign* account
(bundle.account != persona.team). Unknown persona -> nothing visible (fail closed).
Personas are data: config/policy.yaml (P3), falling back to config/policy.stub.yaml.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from . import redact as _redact
from .config import CONFIG_DIR

_cache: dict = {"sig": None, "data": None}


def _policy_file() -> Path:
    real = CONFIG_DIR / "policy.yaml"
    return real if real.exists() else CONFIG_DIR / "policy.stub.yaml"


def signature() -> str:
    """Changes whenever the policy data changes (used for caching visibility)."""
    p = _policy_file()
    try:
        return f"{p}:{p.stat().st_mtime_ns}"
    except OSError:
        return str(p)


def load_policy() -> dict:
    sig = signature()
    if _cache["sig"] != sig:
        p = _policy_file()
        _cache["data"] = yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}
        _cache["sig"] = sig
    return _cache["data"] or {}


def list_personas() -> list[dict]:
    personas = load_policy().get("personas") or {}
    if isinstance(personas, list):
        personas = {p["id"]: p for p in personas}
    return [{"id": pid, **(v or {})} for pid, v in personas.items()]


def get_persona(persona_id: str | None) -> dict | None:
    if not persona_id:
        return None
    for p in list_personas():
        if p["id"] == persona_id:
            return p
    return None


def visible(persona: dict | None, concept_meta: dict) -> tuple[bool, str]:
    if not persona:
        return False, "stub:unknown-persona"
    sens = (concept_meta.get("sensitivity") or "confidential").lower()
    if concept_meta.get("group") == "account" and concept_meta.get("account") != persona.get("team"):
        if sens not in ("public", "internal"):
            return False, "stub:foreign-confidential"
    return True, "stub:allow"


def redact(persona: dict | None, concept: dict) -> dict:
    return _redact.redact(persona, concept, visible)
