"""Bundle indexer: concepts, FTS5, links, aliases, sources/footnotes, freshness meta.

Auto-reindex: `ensure_fresh()` compares a cheap per-bundle signature (file count,
max mtime, total size) with the stored one and re-indexes only changed bundles.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from . import md
from .config import Bundle, bundles_yaml, load_bundles
from .db import connect, get_kv, set_kv

_lock = threading.Lock()
_last_check = 0.0
_INDEX_FORMAT = 3


def _interval() -> float:
    return float(os.environ.get("PI_REINDEX_INTERVAL", "1.0"))


def _json_default(o):
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    return str(o)


def _iso(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return str(v)


def iter_bundle_files(root: Path):
    """All .md files of a bundle (including reserved ones), skipping hidden dirs."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for fn in sorted(filenames):
            if fn.endswith(".md"):
                yield Path(dirpath) / fn


def bundle_signature(b: Bundle) -> str:
    n, mx, size = 0, 0, 0
    if b.path.is_dir():
        for p in iter_bundle_files(b.path):
            st = p.stat()
            n += 1
            mx = max(mx, st.st_mtime_ns)
            size += st.st_size
    return f"{_INDEX_FORMAT}|{b.path}|{n}|{mx}|{size}"


def _registry_hash() -> str:
    try:
        return hashlib.sha1(bundles_yaml().read_bytes()).hexdigest()
    except OSError:
        return ""


@dataclass
class _Concept:
    id: str
    path: Path
    fm: dict
    body: str
    mtime: float
    links: list = field(default_factory=list)


def _parse_bundle(b: Bundle) -> list[_Concept]:
    out = []
    for p in iter_bundle_files(b.path):
        if p.name in md.RESERVED:
            continue
        cid = p.relative_to(b.path).with_suffix("").as_posix()
        text = p.read_text(encoding="utf-8", errors="replace")
        fm, body = md.parse_frontmatter(text)
        out.append(_Concept(cid, p, fm, body, p.stat().st_mtime))
    return out


def _alias_keys(cid: str, alias: str) -> set[str]:
    folder = cid.rsplit("/", 1)[0] if "/" in cid else ""
    keys = set()
    for n in {md.norm_ref(alias), md.slugify(md.norm_ref(alias))}:
        if not n:
            continue
        keys.add(n)
        if "/" not in n and folder:
            keys.add(f"{folder}/{n}")
    keys.discard(cid)
    return keys


def index_bundle(conn: sqlite3.Connection, b: Bundle, signature: str | None = None) -> int:
    concepts = _parse_bundle(b)
    ids = {c.id for c in concepts}
    alias_map: dict[str, str] = {}
    for c in concepts:
        al = c.fm.get("aliases") or []
        if isinstance(al, str):
            al = [al]
        for a in al:
            for k in _alias_keys(c.id, str(a)):
                if k not in ids:
                    alias_map.setdefault(k, c.id)

    def resolve(ref_id: str) -> str | None:
        if ref_id in ids:
            return ref_id
        low = ref_id.lower()
        return alias_map.get(low) or alias_map.get(md.slugify(low)) or (low if low in ids else None)

    def resolve_link(src_id: str, resource: str) -> str | None:
        target = md.resolve_target(src_id, resource)
        if not target:
            return None
        kind, path = target
        if kind == "folder":
            # Extensionless links (`../people/jane`) may name a concept; explicit folder
            # links (`people/`, `people/index.md`) never do.
            plain = resource.strip().split("#", 1)[0].split("?", 1)[0]
            if not path or plain.endswith("/") or plain.lower().endswith(".md"):
                return None
        return resolve(path)

    titles = {c.id: str(c.fm.get("title") or c.id) for c in concepts}
    sens = {c.id: str(c.fm.get("sensitivity") or "confidential").lower() for c in concepts}
    title_to_id = {}
    for cid, t in titles.items():
        title_to_id.setdefault(t.strip().lower(), cid)

    link_rows, ref_rows, rows = [], [], []
    for c in concepts:
        # --- links
        def _fts_link(m, c=c):
            text, target = m.group(1), m.group(2)
            dst = resolve_link(c.id, target)
            if dst:
                link_rows.append((b.id, c.id, dst, text, target))
                if sens[dst] == "confidential" and text.strip().lower() == titles[dst].strip().lower():
                    return ""
            return text

        fts_body = md.LINK_RE.sub(_fts_link, md.strip_footnote_defs(c.body))
        fts_body = md.FOOTNOTE_REF_RE.sub("", fts_body)

        # --- sources (frontmatter)
        src_ids = {}
        for s in c.fm.get("sources") or []:
            if isinstance(s, dict):
                key, res, label = s.get("id"), s.get("resource") or s.get("path"), s.get("title")
            else:
                key, res, label = None, str(s), None
            dst = None
            if res and not md.SCHEME_RE.match(str(res)):
                resource = str(res).strip()
                # Sources are bundle-root paths unless explicitly relative.
                if resource.startswith(("./", "../")):
                    dst = resolve_link(c.id, resource)
                else:
                    dst = resolve_link("", "/" + resource.lstrip("/"))
            if dst is None and label:
                dst = title_to_id.get(str(label).strip().lower())
            if key:
                src_ids[str(key)] = dst
            ref_rows.append((b.id, c.id, "source", key, dst, label))

        # --- footnotes
        for m in md.FOOTNOTE_DEF_RE.finditer(c.body):
            key, label = m.group(1), m.group(2).strip()
            link = md.LINK_RE.search(m.group(0))
            # A footnote key alone never names a concept: only a matching source,
            # title, or explicit link does.
            dst = src_ids.get(key) or title_to_id.get(label.lower())
            if dst is None and link:
                dst = resolve_link(c.id, link.group(2))
            ref_rows.append((b.id, c.id, "footnote", key, dst, label))

        fm = c.fm
        tags = fm.get("tags") or []
        tags_s = " ".join(map(str, tags)) if isinstance(tags, list) else str(tags)
        gen = fm.get("generated")
        gen_at = _iso(gen.get("at")) if isinstance(gen, dict) else _iso(gen)
        rows.append((
            b.id, c.id, titles[c.id], str(fm.get("description") or ""), tags_s, sens[c.id],
            str(fm.get("type") or ""), _iso(fm.get("status")),
            str(c.path), json.dumps(fm, default=_json_default, ensure_ascii=False), c.body,
            gen_at, _iso(fm.get("stale_after")), c.mtime, fts_body,
        ))

    log_file = b.path / "log.md"
    log_latest = md.log_latest(log_file.read_text(encoding="utf-8")) if log_file.exists() else None

    conn.execute("BEGIN IMMEDIATE")
    try:
        _delete_bundle(conn, b.id)
        for r in rows:
            cur = conn.execute(
                "INSERT INTO concepts(bundle,id,title,description,tags,sensitivity,type,status,path,"
                "frontmatter_json,body,generated_at,stale_after,mtime) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                r[:14],
            )
            conn.execute("INSERT INTO fts(rowid,title,description,tags,body) VALUES(?,?,?,?,?)",
                         (cur.lastrowid, r[2], r[3], r[4], r[14]))
        conn.executemany("INSERT INTO links(bundle,src,dst,text,target) VALUES(?,?,?,?,?)", link_rows)
        conn.executemany("INSERT INTO refs(bundle,src,kind,key,dst,label) VALUES(?,?,?,?,?,?)", ref_rows)
        conn.executemany("INSERT OR IGNORE INTO aliases(bundle,alias,id) VALUES(?,?,?)",
                         [(b.id, k, v) for k, v in alias_map.items()])
        conn.execute(
            "INSERT OR REPLACE INTO bundle_meta(bundle,signature,concept_count,indexed_at,log_latest) "
            "VALUES(?,?,?,?,?)",
            (b.id, signature or bundle_signature(b), len(rows), time.time(), log_latest),
        )
        _bump_version(conn)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return len(rows)


def _delete_bundle(conn: sqlite3.Connection, bundle_id: str) -> None:
    conn.execute("DELETE FROM fts WHERE rowid IN (SELECT cid FROM concepts WHERE bundle=?)", (bundle_id,))
    for t in ("concepts", "links", "aliases", "refs", "bundle_meta"):
        conn.execute(f"DELETE FROM {t} WHERE bundle=?", (bundle_id,))


def _bump_version(conn: sqlite3.Connection) -> None:
    v = int(get_kv(conn, "index_version", "0") or 0) + 1
    set_kv(conn, "index_version", str(v))
    set_kv(conn, "indexed_at", str(time.time()))


def index_version(conn: sqlite3.Connection | None = None) -> int:
    conn = conn or connect()
    return int(get_kv(conn, "index_version", "0") or 0)


def reindex(force: bool = False) -> dict:
    """Index all registered bundles (only changed ones unless force). Returns stats."""
    t0 = time.perf_counter()
    conn = connect()
    bundles = load_bundles()
    stored = {r["bundle"]: r["signature"] for r in conn.execute("SELECT bundle, signature FROM bundle_meta")}
    changed = []
    for b in bundles:
        sig = bundle_signature(b)
        if force or stored.get(b.id) != sig:
            index_bundle(conn, b, sig)
            changed.append(b.id)
    registered = {b.id for b in bundles}
    removed = [bid for bid in stored if bid not in registered]
    if removed:
        conn.execute("BEGIN IMMEDIATE")
        for bid in removed:
            _delete_bundle(conn, bid)
        _bump_version(conn)
        conn.execute("COMMIT")
    set_kv(conn, "registry_hash", _registry_hash())
    concepts = conn.execute("SELECT COUNT(*) FROM concepts").fetchone()[0]
    return {
        "bundles": len(bundles),
        "concepts": concepts,
        "reindexed": changed,
        "removed": removed,
        "ms": round((time.perf_counter() - t0) * 1000, 1),
    }


def ensure_fresh(force_check: bool = False) -> None:
    """Called at the start of every tool/API call. Cheap; throttled by PI_REINDEX_INTERVAL."""
    global _last_check
    now = time.monotonic()
    if not force_check and now - _last_check < _interval():
        return
    with _lock:
        if not force_check and now - _last_check < _interval():
            return
        reindex()
        _last_check = time.monotonic()
