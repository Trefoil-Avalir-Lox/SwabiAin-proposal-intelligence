"""Bundle selection per persona (read fresh on every call -> takes effect immediately).

A persona that never saved a selection has all registered bundles selected.
An explicitly saved empty selection means: nothing selected.
"""
from __future__ import annotations

import time

from .config import load_bundles
from .db import connect


def get_selection(persona: str) -> list[str]:
    conn = connect()
    registered = [b.id for b in load_bundles()]
    if not conn.execute("SELECT 1 FROM selection_meta WHERE persona=?", (persona,)).fetchone():
        return registered
    chosen = {r[0] for r in conn.execute("SELECT bundle FROM selection WHERE persona=?", (persona,))}
    return [b for b in registered if b in chosen]


def set_selection(persona: str, bundles: list[str]) -> list[str]:
    registered = {b.id for b in load_bundles()}
    unknown = [b for b in bundles if b not in registered]
    if unknown:
        raise ValueError(f"unknown bundle(s): {', '.join(unknown)}")
    conn = connect()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("DELETE FROM selection WHERE persona=?", (persona,))
        conn.executemany("INSERT OR IGNORE INTO selection(persona,bundle) VALUES(?,?)",
                         [(persona, b) for b in bundles])
        conn.execute("INSERT OR REPLACE INTO selection_meta(persona,updated_at) VALUES(?,?)",
                     (persona, time.time()))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return get_selection(persona)


# ---------------------------------------------------------------- preferences (UI language)

def _preference_rules() -> dict:
    import yaml

    from .config import CONFIG_DIR

    f = CONFIG_DIR / "preferences.yaml"
    data = (yaml.safe_load(f.read_text(encoding="utf-8")) if f.is_file() else None) or {}
    languages = {str(k): str(v) for k, v in (data.get("languages") or {"en": "English"}).items()}
    default = str(data.get("default_language") or next(iter(languages)))
    if default not in languages:
        raise ValueError(f"default_language {default!r} is not in languages")
    return {"languages": languages, "default_language": default}


def get_preferences(persona: str) -> dict:
    """Saved preferences of a persona; defaults from config/preferences.yaml until saved."""
    rules = _preference_rules()
    row = connect().execute("SELECT language FROM preferences WHERE persona=?", (persona,)).fetchone()
    lang = row[0] if row and row[0] in rules["languages"] else rules["default_language"]
    return {"language": lang, "language_name": rules["languages"][lang],
            "languages": rules["languages"]}


def set_preferences(persona: str, language: str) -> dict:
    rules = _preference_rules()
    if language not in rules["languages"]:
        raise ValueError(f"unknown language {language!r}; use one of {', '.join(rules['languages'])}")
    connect().execute(
        "INSERT INTO preferences(persona, language, updated_at) VALUES(?,?,?) "
        "ON CONFLICT(persona) DO UPDATE SET language=excluded.language, updated_at=excluded.updated_at",
        (persona, language, time.time()))
    return get_preferences(persona)
