"""Store raw access decisions in SQLite and export persona-level activity."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from .db import connect

FIELDS = ["ts", "persona", "tool", "query", "bundle", "concept_id", "decision", "reason"]


def log_access(persona: str | None, tool: str, query: str | None = None, bundle: str | None = None,
               concept_id: str | None = None, decision: str = "allowed", reason: str | None = None) -> None:
    connect().execute(
        "INSERT INTO access_log(ts,persona,tool,query,bundle,concept_id,decision,reason) VALUES(?,?,?,?,?,?,?,?)",
        (datetime.now(timezone.utc).isoformat(timespec="milliseconds"), persona, tool, query, bundle,
         concept_id, decision, reason),
    )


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
