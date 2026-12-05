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
