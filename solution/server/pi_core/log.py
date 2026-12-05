"""Store raw access decisions in SQLite and export persona-level activity."""
from __future__ import annotations

import csv
import io
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from .db import connect

FIELDS = ["ts", "persona", "tool", "query", "bundle", "concept_id", "decision", "reason"]
_INSERT = "INSERT INTO access_log(ts,persona,tool,query,bundle,concept_id,decision,reason) VALUES(?,?,?,?,?,?,?,?)"
_local = threading.local()


def log_access(persona: str | None, tool: str, query: str | None = None, bundle: str | None = None,
               concept_id: str | None = None, decision: str = "allowed", reason: str | None = None) -> None:
    row = (datetime.now(timezone.utc).isoformat(timespec="milliseconds"), persona, tool, query, bundle,
           concept_id, decision, reason)
    buffer = getattr(_local, "buffer", None)
    if buffer is not None:
        buffer.append(row)
    else:
        connect().execute(_INSERT, row)


@contextmanager
def deferred():
    """Hold audit rows until the caller's read transaction has ended.

    Read calls run in a snapshot transaction. Writing the log inside it would turn the
    snapshot into a write transaction, which blocks other processes and can fail with
    SQLITE_BUSY in WAL mode. The rows are written even when the call fails.
    """
    if getattr(_local, "buffer", None) is not None:
        yield
        return
    _local.buffer = []
    try:
        yield
    finally:
        rows, _local.buffer = _local.buffer, None
        if rows:
            conn = connect()
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.executemany(_INSERT, rows)
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise


def read_log(persona: str, limit: int) -> list[dict]:
    rows = connect().execute(
        "SELECT * FROM access_log WHERE persona=? AND COALESCE(reason, '') NOT GLOB 'redacted_link*' "
        "ORDER BY seq DESC LIMIT ?",
        (persona, limit),
    )
    return [{k: r[k] for k in FIELDS} for r in rows]


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS)
    w.writeheader()
    # Spreadsheet applications can interpret text as a formula even in a quoted cell.
    for row in rows:
        w.writerow({
            key: "'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r", "\n"))
            else value
            for key, value in row.items()
        })
    return buf.getvalue()
