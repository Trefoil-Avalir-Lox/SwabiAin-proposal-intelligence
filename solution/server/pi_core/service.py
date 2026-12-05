"""Tool implementations shared by both facades (MCP + REST).

Every entry point:
  1. ensure_fresh()             -> auto-reindex on bundle changes
  2. persona + selection        -> read fresh on every call
  3. allowed = policy.visible ∩ selection, loaded into temp.allowed BEFORE any ranking/lookup
  4. output passes policy.redact(); hidden things never appear (no title/id/snippet/count)
  5. access log entry
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone

from . import indexer, md, policy, state
from . import search as fts
from .config import Bundle, bundles_yaml, db_path, load_bundles
from .db import connect
from .log import log_access

NOT_FOUND = {"error": "not_found", "detail": "No such concept in your selected bundles."}

# ---------------------------------------------------------------- visibility

_meta_cache: dict = {"v": None, "rows": None}
_vis_cache: dict = {}


def _metas(conn) -> dict[int, dict]:
    v = (str(db_path()), indexer.index_version(conn), str(bundles_yaml()))
    if _meta_cache["v"] != v:
        reg = {b.id: b for b in load_bundles()}
        rows = {}
        for r in conn.execute("SELECT cid, bundle, id, title, sensitivity, type FROM concepts"):
            b = reg.get(r["bundle"])
            rows[r["cid"]] = {
                "bundle": r["bundle"], "id": r["id"], "title": r["title"], "sensitivity": r["sensitivity"],
                "type": r["type"], "group": b.group if b else None, "account": b.account if b else None,
            }
        _meta_cache.update(v=v, rows=rows)
        _vis_cache.clear()
    return _meta_cache["rows"]


def _visibility(conn, persona: dict | None) -> dict[int, tuple[bool, str]]:
    metas = _metas(conn)
    key = (json.dumps(persona, sort_keys=True, default=str), _meta_cache["v"], policy.signature())
    vis = _vis_cache.get(key)
    if vis is None:
        vis = {cid: policy.visible(persona, m) for cid, m in metas.items()}
        if len(_vis_cache) > 64:
            _vis_cache.clear()
        _vis_cache[key] = vis
    return vis


class Ctx:
    def __init__(self, persona_id: str | None):
        indexer.ensure_fresh()
        self.conn = connect()
        self.persona_id = persona_id
        self.persona = policy.get_persona(persona_id)
        self.registry: dict[str, Bundle] = {b.id: b for b in load_bundles()}
        self.selection = set(state.get_selection(persona_id)) if self.persona else set()
        self.metas = _metas(self.conn)
        self.vis = _visibility(self.conn, self.persona)

    def visible_cids(self) -> set[int]:
        return {cid for cid, (ok, _) in self.vis.items() if ok}

    def usable_cids(self, bundles: set[str] | None = None) -> set[int]:
        scope = self.selection if bundles is None else (self.selection & bundles)
        return {cid for cid in self.visible_cids() if self.metas[cid]["bundle"] in scope}

    def load_allowed(self, cids: set[int]) -> None:
        self.conn.execute("DELETE FROM temp.allowed")
        self.conn.executemany("INSERT INTO temp.allowed(cid) VALUES(?)", [(c,) for c in cids])

    def cid_of(self, bundle: str, cid: str) -> int | None:
        r = self.conn.execute("SELECT cid FROM concepts WHERE bundle=? AND id=?", (bundle, cid)).fetchone()
        return r[0] if r else None

    def usable(self, bundle: str, concept_id: str) -> tuple[bool, str]:
        cid = self.cid_of(bundle, concept_id)
        if cid is None:
            return False, "not_found"
        ok, rule = self.vis.get(cid, (False, "unknown"))
        if not ok:
            return False, f"policy:{rule}"
        if bundle not in self.selection:
            return False, "not_selected"
        return True, f"policy:{rule}"

    def resolve_bundle(self, name: str | None) -> str | None:
        if not name:
            return None
        n = name.strip().strip("/").lower()
        if n in self.registry:
            return n
        cands = [b for b in self.registry if b.split("/")[-1] == n or b.endswith("/" + n)]
        return cands[0] if len(cands) == 1 else None

    def resolve_concept(self, bundle: str, ref: str) -> tuple[str | None, bool]:
        """-> (canonical id, via_alias). Accepts id, path with .md, bundle-prefixed or old alias."""
        n = md.norm_ref(ref)
        if n.startswith(bundle + "/"):
            n = n[len(bundle) + 1:]
        if self.cid_of(bundle, n) is not None:
            return n, False
        for key in (n, md.slugify(n)):
            r = self.conn.execute("SELECT id FROM aliases WHERE bundle=? AND alias=?", (bundle, key)).fetchone()
            if r:
                return r[0], True
        if self.cid_of(bundle, md.slugify(n)) is not None:
            return md.slugify(n), False
        return None, False


def _ref(bundle: str, cid: str) -> str:
    return f"{bundle}:{cid}"


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _is_stale(stale_after: str | None, now: datetime | None = None) -> bool:
    d = _parse_dt(stale_after)
    return bool(d and d < (now or datetime.now(timezone.utc)))


def _redacted(ctx: Ctx, bundle: str, concept_id: str, row=None) -> dict:
    """Build the concept dict for policy.redact() and apply it."""
    conn = ctx.conn
    if row is None:
        row = conn.execute("SELECT * FROM concepts WHERE bundle=? AND id=?", (bundle, concept_id)).fetchone()
    links = conn.execute("SELECT target, dst FROM links WHERE bundle=? AND src=?", (bundle, concept_id)).fetchall()
    refs = [dict(r) for r in conn.execute(
        "SELECT kind, key, dst, label FROM refs WHERE bundle=? AND src=?", (bundle, concept_id))]
    dsts = {l["dst"] for l in links} | {r["dst"] for r in refs if r["dst"]}
    target_meta = {}
    for d in dsts:
        cid = ctx.cid_of(bundle, d)
        if cid is not None:
            target_meta[d] = ctx.metas[cid]
    concept = {
        "bundle": bundle, "id": concept_id, "title": row["title"], "body": row["body"],
        "frontmatter": json.loads(row["frontmatter_json"] or "{}"),
        "link_map": {l["target"]: l["dst"] for l in links}, "refs": refs, "target_meta": target_meta,
    }
    return policy.redact(ctx.persona, concept)


def _log_redactions(ctx: Ctx, tool: str, bundle: str, red: dict) -> None:
    for dst in red.get("redactions") or []:
        log_access(ctx.persona_id, tool, bundle=bundle, concept_id=dst, decision="denied", reason="redacted_link")


# ---------------------------------------------------------------- tools


def search(persona_id: str | None, query: str, limit: int = 8, bundles: list[str] | None = None) -> dict:
    t0 = time.perf_counter()
    ctx = Ctx(persona_id)
    limit = max(1, min(int(limit or 8), 50))
    scope = None
    if bundles:
        scope = {b for b in (ctx.resolve_bundle(x) for x in bundles) if b}
    ctx.load_allowed(ctx.usable_cids(scope))
    rows = fts.fts_search(ctx.conn, query, limit)
    terms = fts.parse_terms(query)
    now = datetime.now(timezone.utc)
    results = []
    for r in rows:
        red = _redacted(ctx, r["bundle"], r["id"])
        snip = fts.snippet(md.plain_text(red["body"]), terms) or r["description"]
        results.append({
            "ref": _ref(r["bundle"], r["id"]), "bundle": r["bundle"], "id": r["id"], "title": r["title"],
            "type": r["type"], "sensitivity": r["sensitivity"], "stale": _is_stale(r["stale_after"], now),
            "score": round(-r["score"], 3), "snippet": snip,
        })
    log_access(persona_id, "search", query=query, bundle=",".join(sorted(scope)) if scope else None,
               concept_id=",".join(x["ref"] for x in results) or None,
               decision="allowed" if ctx.persona else "denied",
               reason=None if ctx.persona else "unknown_persona")
    return {"query": query, "selected_bundles": sorted(ctx.selection), "results": results,
            "ms": round((time.perf_counter() - t0) * 1000, 1)}


def _split_ref(ctx: Ctx, bundle: str | None, concept_id: str) -> tuple[str | None, str]:
    concept_id = (concept_id or "").strip()
    if ":" in concept_id and not bundle:
        bundle, concept_id = concept_id.split(":", 1)
    b = ctx.resolve_bundle(bundle)
    if b is None and not bundle:  # "portfolio/sap/items/rise-path"
        n = md.norm_ref(concept_id)
        for bid in sorted(ctx.registry, key=len, reverse=True):
            if n.startswith(bid + "/"):
                return bid, n[len(bid) + 1:]
    return b, concept_id


def open_concept(persona_id: str | None, bundle: str | None, concept_id: str) -> dict:
    ctx = Ctx(persona_id)
    b, ref = _split_ref(ctx, bundle, concept_id)
    canon, via_alias = ctx.resolve_concept(b, ref) if b else (None, False)
    ok, reason = ctx.usable(b, canon) if canon else (False, "not_found")
    if not ok:
        log_access(persona_id, "open_concept", query=concept_id, bundle=b or bundle,
                   concept_id=canon if reason != "not_found" else None, decision="denied", reason=reason)
        return dict(NOT_FOUND)
    row = ctx.conn.execute("SELECT * FROM concepts WHERE bundle=? AND id=?", (b, canon)).fetchone()
    red = _redacted(ctx, b, canon, row)
    _log_redactions(ctx, "open_concept", b, red)
    log_access(persona_id, "open_concept", query=concept_id, bundle=b, concept_id=canon,
               decision="allowed", reason=reason)
    out = {"ref": _ref(b, canon), "bundle": b, "id": canon, "title": row["title"],
           "stale": _is_stale(row["stale_after"]), "frontmatter": red["frontmatter"], "body": red["body"].strip()}
    if via_alias:
        out["resolved_from"] = ref
    return out


def get_links(persona_id: str | None, bundle: str | None, concept_id: str) -> dict:
    ctx = Ctx(persona_id)
    b, ref = _split_ref(ctx, bundle, concept_id)
    canon, _ = ctx.resolve_concept(b, ref) if b else (None, False)
    ok, reason = ctx.usable(b, canon) if canon else (False, "not_found")
    if not ok:
        log_access(persona_id, "get_links", query=concept_id, bundle=b or bundle,
                   concept_id=canon if reason != "not_found" else None, decision="denied", reason=reason)
        return dict(NOT_FOUND)

    def side(sql: str) -> list[dict]:
        out, seen, hidden = [], set(), 0
        for r in ctx.conn.execute(sql, (b, canon)):
            other = r["other"]
            if other in seen:
                continue
            seen.add(other)
            if not ctx.usable(b, other)[0]:
                hidden += 1
                continue
            cid = ctx.cid_of(b, other)
            out.append({"ref": _ref(b, other), "id": other, "title": ctx.metas[cid]["title"], "text": r["text"]})
        if hidden:
            log_access(persona_id, "get_links", bundle=b, concept_id=canon, decision="denied",
                       reason=f"redacted_link:{hidden}")
        return out

    outgoing = side("SELECT dst AS other, text FROM links WHERE bundle=? AND src=? ORDER BY rowid")
    incoming = side("SELECT src AS other, text FROM links WHERE bundle=? AND dst=? ORDER BY src")
    log_access(persona_id, "get_links", query=concept_id, bundle=b, concept_id=canon, decision="allowed", reason=reason)
    return {"ref": _ref(b, canon), "outgoing": outgoing, "incoming": incoming}


def _folder_has_visible(ctx: Ctx, bundle: str, folder: str, usable: set[int]) -> bool:
    prefix = folder.strip("/") + "/" if folder.strip("/") else ""
    return any(ctx.metas[c]["bundle"] == bundle and ctx.metas[c]["id"].startswith(prefix) for c in usable)


def get_bundle_index(persona_id: str | None, bundle: str, folder: str = "") -> dict:
    ctx = Ctx(persona_id)
    b = ctx.resolve_bundle(bundle)
    folder = md.norm_ref(folder or "")
    if b is None or b not in ctx.selection or not ctx.persona:
        log_access(persona_id, "get_bundle_index", query=folder, bundle=bundle, decision="denied",
                   reason="not_selected" if b else "not_found")
        return {"error": "not_found", "detail": "Bundle not registered or not selected."}
    usable = ctx.usable_cids({b})
    root = ctx.registry[b].path
    idx = root / folder / "index.md" if folder else root / "index.md"
    if ".." in folder.split("/") or not idx.is_file() or not _folder_has_visible(ctx, b, folder, usable):
        log_access(persona_id, "get_bundle_index", query=folder, bundle=b, decision="denied", reason="not_found")
        return {"error": "not_found", "detail": "No such folder index."}
    src_id = f"{folder}/index" if folder else "index"
    lines, hidden = [], 0
    section: list[str] = []
    pending_heading: list[str] = []

    def flush():
        nonlocal section, pending_heading
        if section:
            lines.extend(pending_heading + section)
        pending_heading, section = [], []

    for item in md.parse_index(idx.read_text(encoding="utf-8")):
        if item["kind"] == "heading":
            flush()
            pending_heading = ["", "#" * item["level"] + " " + item["text"]]
            continue
        if item["kind"] == "text":
            continue
        r = md.resolve_target(src_id, item["target"])
        if not r:
            continue
        kind, path = r
        if kind == "concept":
            canon, _ = ctx.resolve_concept(b, path)
            cid = ctx.cid_of(b, canon) if canon else None
            if cid is None or cid not in usable:
                hidden += 1
                continue
            section.append(f"* [{item['title']}] `{_ref(b, canon)}` - {item['description']}".rstrip(" -"))
        else:
            if not _folder_has_visible(ctx, b, path, usable):
                hidden += 1
                continue
            section.append(f"* [{item['title']}] folder `{path}/` - {item['description']}".rstrip(" -"))
    flush()
    if hidden:
        log_access(persona_id, "get_bundle_index", query=folder, bundle=b, decision="denied",
                   reason=f"redacted_link:{hidden}")
    log_access(persona_id, "get_bundle_index", query=folder, bundle=b, decision="allowed")
    return {"bundle": b, "folder": folder, "index": "\n".join(lines).strip()}


def _owner_team(ctx: Ctx, b: Bundle, usable: set[int]) -> dict:
    if b.owner_team:
        return {"owner_team": b.owner_team, "owner_lead": None}
    rows = ctx.conn.execute(
        "SELECT cid, id, title, body FROM concepts WHERE bundle=? AND type IN ('Team Directory','Account Team') "
        "ORDER BY id", (b.id,)).fetchall()
    for r in rows:
        if r["cid"] not in usable:
            continue
        text = _redacted(ctx, b.id, r["id"])["body"]
        lead = None
        m = re.search(r"^\|(?!\s*-)(?!\s*Name\s*\|)\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", text, re.M)
        if m:
            lead = f"{md.plain_text(m.group(1))} ({md.plain_text(m.group(2))})"
        else:
            m = re.search(r"^\s*[-*]\s+\*\*(.+?)\*\*\s*[–—-]\s*(.+)$", text, re.M)
            if m:
                lead = f"{md.plain_text(m.group(1))} ({md.plain_text(m.group(2))})"
        return {"owner_team": r["title"], "owner_lead": lead}
    return {"owner_team": None, "owner_lead": None}


def _bundle_card(ctx: Ctx, b: Bundle, visible: set[int]) -> dict:
    mine = {c for c in visible if ctx.metas[c]["bundle"] == b.id}
    meta = ctx.conn.execute("SELECT * FROM bundle_meta WHERE bundle=?", (b.id,)).fetchone()
    title, desc = b.title, b.description
    idx = b.path / "index.md"
    if (not title or not desc) and idx.is_file():
        for item in md.parse_index(idx.read_text(encoding="utf-8")):
            if item["kind"] != "entry":
                continue
            r = md.resolve_target("index", item["target"])
            if r and r[0] == "concept":
                cid = ctx.cid_of(b.id, r[1])
                if cid in mine:
                    title = title or item["title"]
                    desc = desc or item["description"]
                    break
    now = datetime.now(timezone.utc)
    stale, gen_max = 0, None
    if mine:
        q = ",".join("?" * len(mine))
        for r in ctx.conn.execute(f"SELECT generated_at, stale_after FROM concepts WHERE cid IN ({q})", list(mine)):
            stale += _is_stale(r["stale_after"], now)
            if r["generated_at"] and (gen_max is None or r["generated_at"] > gen_max):
                gen_max = r["generated_at"]
    return {
        "id": b.id, "group": b.group, "title": title or b.id, "description": desc or "",
        **_owner_team(ctx, b, mine),
        "size_visible": len(mine),
        "last_update": (meta["log_latest"] if meta else None) or (gen_max[:10] if gen_max else None),
        "last_generated": gen_max,
        "stale_count": stale,
        "selected": b.id in ctx.selection,
    }


def list_bundles(persona_id: str | None) -> list[dict]:
    ctx = Ctx(persona_id)
    visible = ctx.visible_cids()
    cards = [_bundle_card(ctx, b, visible) for b in ctx.registry.values()]
    log_access(persona_id, "list_bundles", decision="allowed" if ctx.persona else "denied",
               reason=None if ctx.persona else "unknown_persona")
    return cards


def suggest_bundles(persona_id: str | None, topic: str, top: int = 3) -> list[dict]:
    """Rank bundles for a topic by hits among *visible* concepts (selection ignored on purpose)."""
    ctx = Ctx(persona_id)
    ctx.load_allowed(ctx.visible_cids())
    rows = fts.fts_all(ctx.conn, topic)
    terms = fts.parse_terms(topic)
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.setdefault(r["bundle"], {"bundle_id": r["bundle"], "hits": 0, "score": 0.0, "top": []})
        g["hits"] += 1
        if len(g["top"]) < top:
            g["score"] += -r["score"]
            red = _redacted(ctx, r["bundle"], r["id"])
            g["top"].append({"id": r["id"], "ref": _ref(r["bundle"], r["id"]), "title": r["title"],
                             "snippet": fts.snippet(md.plain_text(red["body"]), terms, 160)})
    out = sorted(groups.values(), key=lambda g: (-g["score"], -g["hits"]))
    for g in out:
        g["score"] = round(g["score"], 3)
        g["selected"] = g["bundle_id"] in ctx.selection
    log_access(persona_id, "suggest_bundles", query=topic,
               concept_id=",".join(g["bundle_id"] for g in out) or None, decision="allowed")
    return out


def select_bundles(persona_id: str | None, bundles: list[str], mode: str = "replace") -> dict:
    ctx = Ctx(persona_id)
    if not ctx.persona:
        log_access(persona_id, "select_bundles", decision="denied", reason="unknown_persona")
        return {"error": "unknown_persona", "detail": "No persona/workspace configured."}
    resolved, unknown = [], []
    for x in bundles or []:
        b = ctx.resolve_bundle(x)
        (resolved if b else unknown).append(b or x)
    current = set(ctx.selection)
    if mode == "add":
        new = current | set(resolved)
    elif mode == "remove":
        new = current - set(resolved)
    else:
        new = set(resolved)
    sel = state.set_selection(persona_id, sorted(new))
    log_access(persona_id, "select_bundles", query=f"{mode}:{','.join(bundles or [])}",
               bundle=",".join(sel), decision="allowed")
    out = {"selected": sel}
    if unknown:
        out["unknown"] = unknown
        out["available"] = sorted(ctx.registry)
    return out
