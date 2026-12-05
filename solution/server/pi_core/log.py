"""Access log — minimal version by P1 (P3 may extend: export formats, reasons)."""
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


def read_log(persona: str | None = None, limit: int = 1000) -> list[dict]:
    sql = "SELECT * FROM access_log"
    args: list = []
    if persona:
        sql += " WHERE persona=?"
        args.append(persona)
    sql += " ORDER BY seq DESC LIMIT ?"
    args.append(limit)
    return [{k: r[k] for k in FIELDS} for r in connect().execute(sql, args)]


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()
