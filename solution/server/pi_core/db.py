"""SQLite connection + schema (§6 Schnittstelle 3)."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from .config import db_path

SCHEMA = """
CREATE TABLE IF NOT EXISTS concepts (
    cid INTEGER PRIMARY KEY,
    bundle TEXT NOT NULL,
    id TEXT NOT NULL,
    title TEXT,
    description TEXT,
    tags TEXT,
    sensitivity TEXT,
    type TEXT,
    status TEXT,
    path TEXT,
    frontmatter_json TEXT,
    body TEXT,
    generated_at TEXT,
    stale_after TEXT,
    mtime REAL,
    UNIQUE(bundle, id)
);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
    title, description, tags, body, tokenize = 'porter unicode61'
);
-- resolved relative markdown links between concepts (same bundle only)
CREATE TABLE IF NOT EXISTS links (
    bundle TEXT NOT NULL, src TEXT NOT NULL, dst TEXT NOT NULL, text TEXT, target TEXT
);
CREATE INDEX IF NOT EXISTS links_src ON links(bundle, src);
CREATE INDEX IF NOT EXISTS links_dst ON links(bundle, dst);
-- old paths / names of renamed concepts
CREATE TABLE IF NOT EXISTS aliases (
    bundle TEXT NOT NULL, alias TEXT NOT NULL, id TEXT NOT NULL,
    PRIMARY KEY (bundle, alias)
);
-- non-link references (frontmatter sources, footnotes) -> target concept, for redaction
CREATE TABLE IF NOT EXISTS refs (
    bundle TEXT NOT NULL, src TEXT NOT NULL, kind TEXT NOT NULL,
    key TEXT, dst TEXT, label TEXT
);
CREATE INDEX IF NOT EXISTS refs_src ON refs(bundle, src);
CREATE TABLE IF NOT EXISTS bundle_meta (
    bundle TEXT PRIMARY KEY,
    signature TEXT,
    concept_count INTEGER,
    indexed_at REAL,
    log_latest TEXT,
    index_title TEXT
);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
-- bundle selection per persona (state.py)
CREATE TABLE IF NOT EXISTS selection (persona TEXT NOT NULL, bundle TEXT NOT NULL,
    PRIMARY KEY (persona, bundle));
CREATE TABLE IF NOT EXISTS selection_meta (persona TEXT PRIMARY KEY, updated_at REAL);
-- user preferences per persona (state.py), e.g. output language
CREATE TABLE IF NOT EXISTS preferences (persona TEXT PRIMARY KEY, language TEXT, updated_at REAL);
CREATE TABLE IF NOT EXISTS access_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    persona TEXT,
    tool TEXT,
    query TEXT,
    bundle TEXT,
    concept_id TEXT,
    decision TEXT,
    reason TEXT
);
"""

_local = threading.local()


def connect(path: Path | None = None) -> sqlite3.Connection:
    """Thread-local connection; reopened if PI_DB changes (tests)."""
    path = Path(path or db_path())
    conn = getattr(_local, "conn", None)
    if conn is not None and getattr(_local, "path", None) == path:
        return conn
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(SCHEMA)
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS allowed (cid INTEGER PRIMARY KEY)")
    conn.execute(
        "CREATE VIRTUAL TABLE temp.visible_fts USING fts5(title, description, tags, body, tokenize='porter unicode61')"
    )
    conn.execute("CREATE TEMP TABLE visible_fts_key (signature TEXT)")
    _local.conn, _local.path = conn, path
    return conn


def get_kv(conn: sqlite3.Connection, k: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    return row[0] if row else default


def set_kv(conn: sqlite3.Connection, k: str, v: str) -> None:
    conn.execute("INSERT INTO kv(k, v) VALUES(?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))
