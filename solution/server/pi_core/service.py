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
from functools import wraps

from . import indexer, md, policy, state
from . import search as fts
from .config import Bundle, bundles_yaml, db_path, load_bundles
from .db import connect, get_kv
from .log import deferred as deferred_log
from .log import log_access, read_log

NOT_FOUND = {"error": "not_found", "detail": "No such concept in your selected bundles."}

# ---------------------------------------------------------------- visibility

_meta_cache: dict = {"v": None, "rows": None}
_vis_cache: dict = {}


def _consistent_index(fn):
    """Keep row IDs, policy checks, and output reads on the same index version."""
    @wraps(fn)
    def run(*args, **kwargs):
        indexer.ensure_fresh()
        conn = connect()
        # A deferred read snapshot keeps the call consistent without taking the write
        # lock; audit rows are written after the snapshot ends.
        with deferred_log():
            conn.execute("BEGIN")
            try:
                result = fn(*args, **kwargs)
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
        return result
    return run


def _metas(conn) -> dict[int, dict]:
    v = (str(db_path()), indexer.index_version(conn), str(bundles_yaml()), get_kv(conn, "registry_hash"))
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

    def prepare_search(self, cids: set[int]) -> None:
        # A selection change alters the search corpus and its scoring statistics.
        signature = json.dumps([indexer.index_version(self.conn), policy.signature(), sorted(cids)])
        cached = self.conn.execute("SELECT signature FROM temp.visible_fts_key").fetchone()
        if cached and cached[0] == signature:
            return
        self.conn.execute("DELETE FROM temp.allowed")
        self.conn.executemany("INSERT INTO temp.allowed(cid) VALUES(?)", [(c,) for c in cids])
        rows = self.conn.execute(
            "SELECT c.* FROM concepts c JOIN temp.allowed a ON a.cid = c.cid"
        ).fetchall()
        self.conn.execute("DELETE FROM temp.visible_fts")
        self.conn.executemany(
            "INSERT INTO temp.visible_fts(rowid,title,description,tags,body) VALUES(?,?,?,?,?)",
            (
                (r["cid"], r["title"], r["description"], r["tags"],
                 md.plain_text(_redacted(self, r["bundle"], r["id"], r)["body"]))
                for r in rows
            ),
        )
        self.conn.execute("DELETE FROM temp.visible_fts_key")
        self.conn.execute("INSERT INTO temp.visible_fts_key VALUES(?)", (signature,))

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
    link_map = dict(conn.execute("SELECT target, dst FROM links WHERE bundle=? AND src=?", (bundle, concept_id)))
    refs = [dict(r) for r in conn.execute(
        "SELECT kind, key, dst, label FROM refs WHERE bundle=? AND src=? ORDER BY rowid", (bundle, concept_id))]
    dsts = set(link_map.values()) | {r["dst"] for r in refs if r["dst"]}
    target_meta = {}
    for d in dsts:
        cid = ctx.cid_of(bundle, d)
        if cid is not None:
            target_meta[d] = {**ctx.metas[cid], "cid": cid}
    for link in md.LINK_RE.finditer(row["body"] or ""):
        target = link.group(2)
        if target in link_map:
            continue
        resolved = md.resolve_target(concept_id, target)
        if not resolved:
            continue
        kind, path = resolved
        if kind == "concept":
            # Local concept references without a resolved index entry are withheld.
            link_map[target] = path
        elif not _folder_has_visible(ctx, bundle, path, ctx.visible_cids()):
            link_map[target] = path + "/"
    concept = {
        "bundle": bundle, "id": concept_id, "title": row["title"], "body": row["body"],
        "frontmatter": json.loads(row["frontmatter_json"] or "{}"),
        "link_map": link_map, "refs": refs, "target_meta": target_meta,
    }
    return policy.redact(ctx.persona, concept, lambda _, meta: ctx.vis[meta["cid"]])


def _log_redactions(ctx: Ctx, tool: str, bundle: str, red: dict) -> None:
    for dst in red.get("redactions") or []:
        log_access(ctx.persona_id, tool, bundle=bundle, concept_id=dst, decision="denied", reason="redacted_link")


# ---------------------------------------------------------------- tools


@_consistent_index
def search(persona_id: str | None, query: str, limit: int = 8, bundles: list[str] | None = None) -> dict:
    t0 = time.perf_counter()
    ctx = Ctx(persona_id)
    limit = max(1, min(int(limit or 8), 50))
    scope = None
    if bundles:
        scope = {b for b in (ctx.resolve_bundle(x) for x in bundles) if b}
    ctx.prepare_search(ctx.usable_cids(scope))
    rows = fts.fts_search(ctx.conn, query, limit)
    terms = fts.parse_terms(query)
    now = datetime.now(timezone.utc)
    results = []
    for r in rows:
        red = _redacted(ctx, r["bundle"], r["id"])
        _log_redactions(ctx, "search", r["bundle"], red)
        snip = fts.snippet(md.plain_text(red["body"]), terms) or r["description"]
        results.append({
            "ref": _ref(r["bundle"], r["id"]), "bundle": r["bundle"], "id": r["id"], "title": r["title"],
            "type": r["type"], "sensitivity": r["sensitivity"], "stale": _is_stale(r["stale_after"], now),
            "score": round(-r["score"], 3), "snippet": snip,
        })
        log_access(persona_id, "search", query=query, bundle=r["bundle"], concept_id=r["id"],
                   reason=f"policy:{ctx.vis[r['cid']][1]}")
    if not results:
        log_access(persona_id, "search", query=query, bundle=",".join(sorted(scope)) if scope else None,
                   decision="allowed" if ctx.persona else "denied",
                   reason=None if ctx.persona else "unknown_persona")
    return {"selected_bundles": sorted(ctx.selection), "results": results,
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


@_consistent_index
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


@_consistent_index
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
        out, seen = [], set()
        for r in ctx.conn.execute(sql, (b, canon)):
            other = r["other"]
            if other in seen:
                continue
            seen.add(other)
            if not ctx.usable(b, other)[0]:
                log_access(persona_id, "get_links", bundle=b, concept_id=other,
                           decision="denied", reason="redacted_link")
                continue
            cid = ctx.cid_of(b, other)
            out.append({"ref": _ref(b, other), "id": other, "title": ctx.metas[cid]["title"], "text": r["text"]})
        return out

    outgoing = side("SELECT dst AS other, text FROM links WHERE bundle=? AND src=? ORDER BY rowid")
    incoming = side("SELECT src AS other, text FROM links WHERE bundle=? AND dst=? ORDER BY src")
    log_access(persona_id, "get_links", query=concept_id, bundle=b, concept_id=canon, decision="allowed", reason=reason)
    return {"ref": _ref(b, canon), "outgoing": outgoing, "incoming": incoming}


def _folder_has_visible(ctx: Ctx, bundle: str, folder: str, usable: set[int]) -> bool:
    prefix = folder.strip("/") + "/" if folder.strip("/") else ""
    return any(ctx.metas[c]["bundle"] == bundle and ctx.metas[c]["id"].startswith(prefix) for c in usable)


@_consistent_index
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
    if (
        not idx.resolve().is_relative_to(root.resolve())
        or not _folder_has_visible(ctx, b, folder, usable)
        or not idx.is_file()
    ):
        log_access(persona_id, "get_bundle_index", query=folder, bundle=b, decision="denied", reason="not_found")
        return {"error": "not_found", "detail": "No such folder index."}
    src_id = f"{folder}/index" if folder else "index"
    lines, redacted = [], False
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
                redacted = True
                continue
            section.append(f"* [{item['title']}] `{_ref(b, canon)}` - {item['description']}".rstrip(" -"))
        else:
            if not _folder_has_visible(ctx, b, path, usable):
                redacted = True
                continue
            section.append(f"* [{item['title']}] folder `{path}/` - {item['description']}".rstrip(" -"))
    flush()
    if redacted:
        log_access(persona_id, "get_bundle_index", query=folder, bundle=b, decision="denied",
                   reason="redacted_link")
    log_access(persona_id, "get_bundle_index", query=folder, bundle=b, decision="allowed")
    return {"bundle": b, "folder": folder, "index": "\n".join(lines).strip()}


def _team_contacts(text: str) -> list[dict]:
    """People listed in a team concept: table rows `| Name | Role | Responsibility |` or bullets
    `- **Name** – Role`. Text after redaction, so hidden links are already gone."""
    out = []
    for line in text.splitlines():
        cells = [md.plain_text(c) for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
        if len(cells) >= 2 and cells[0] and not re.fullmatch(r":?-{2,}:?", cells[0]) and cells[0].lower() != "name":
            out.append({"name": cells[0], "role": cells[1], "responsibility": cells[2] if len(cells) > 2 else ""})
            continue
        m = re.match(r"^\s*[-*]\s+\*\*(.+?)\*\*\s*[–—-]\s*(.+)$", line)
        if m:
            out.append({"name": md.plain_text(m.group(1)), "role": md.plain_text(m.group(2)), "responsibility": ""})
    return [c for c in out if c["name"]]


def _owner_team(ctx: Ctx, b: Bundle, usable: set[int]) -> dict:
    if b.owner_team:
        return {"owner_team": b.owner_team, "owner_lead": None, "contacts": []}
    rows = ctx.conn.execute(
        "SELECT cid, id, title, body FROM concepts WHERE bundle=? AND type IN ('Team Directory','Account Team') "
        "ORDER BY id", (b.id,)).fetchall()
    for r in rows:
        if r["cid"] not in usable:
            continue
        contacts = _team_contacts(_redacted(ctx, b.id, r["id"])["body"])
        lead = f"{contacts[0]['name']} ({contacts[0]['role']})" if contacts else None
        return {"owner_team": r["title"], "owner_lead": lead, "owner_ref": _ref(b.id, r["id"]), "contacts": contacts}
    return {"owner_team": None, "owner_lead": None, "contacts": []}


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
        "last_update": (meta["log_latest"] if meta and len(mine) == meta["concept_count"] else None)
        or (gen_max[:10] if gen_max else None),
        "last_generated": gen_max,
        "stale_count": stale,
        "selected": b.id in ctx.selection,
    }


@_consistent_index
def list_bundles(persona_id: str | None) -> list[dict]:
    ctx = Ctx(persona_id)
    visible = ctx.visible_cids()
    cards = [_bundle_card(ctx, b, visible) for b in ctx.registry.values()] if ctx.persona else []
    log_access(persona_id, "list_bundles", decision="allowed" if ctx.persona else "denied",
               reason=None if ctx.persona else "unknown_persona")
    return cards


@_consistent_index
def suggest_bundles(persona_id: str | None, topic: str, top: int = 3) -> list[dict]:
    """Rank bundles for a topic by hits among *visible* concepts (selection ignored on purpose)."""
    ctx = Ctx(persona_id)
    ctx.prepare_search(ctx.visible_cids())
    rows = fts.fts_all(ctx.conn, topic)
    terms = fts.parse_terms(topic)
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.setdefault(r["bundle"], {"bundle_id": r["bundle"], "hits": 0, "score": 0.0, "top": []})
        g["hits"] += 1
        if len(g["top"]) < top:
            g["score"] += -r["score"]
            red = _redacted(ctx, r["bundle"], r["id"])
            _log_redactions(ctx, "suggest_bundles", r["bundle"], red)
            g["top"].append({"id": r["id"], "ref": _ref(r["bundle"], r["id"]), "title": r["title"],
                             "snippet": fts.snippet(md.plain_text(red["body"]), terms, 160)})
            log_access(persona_id, "suggest_bundles", query=topic, bundle=r["bundle"], concept_id=r["id"],
                       reason=f"policy:{ctx.vis[r['cid']][1]}")
    out = sorted(groups.values(), key=lambda g: (-g["score"], -g["hits"]))
    for g in out:
        g["score"] = round(g["score"], 3)
        g["selected"] = g["bundle_id"] in ctx.selection
    if not out:
        log_access(persona_id, "suggest_bundles", query=topic,
                   decision="allowed" if ctx.persona else "denied",
                   reason=None if ctx.persona else "unknown_persona")
    return out


def get_preferences(persona_id: str | None) -> dict:
    """Preferences of the persona bound to this session (never of another persona)."""
    persona = policy.get_persona(persona_id)
    if persona is None:
        log_access(persona_id, "get_preferences", decision="denied", reason="unknown_persona")
        return {"error": "unknown_persona", "detail": "No persona/workspace configured."}
    log_access(persona_id, "get_preferences")
    return {**state.get_preferences(persona_id),
            "user": {"name": persona.get("name"), "role": persona.get("role"), "team": persona.get("team")}}


@_consistent_index
def export_log(persona_id: str, limit: int) -> list[dict]:
    """Expose the persona's activity without raw input or restricted concept identifiers."""
    ctx = Ctx(persona_id)
    if not ctx.persona:
        return []
    visible = {(ctx.metas[cid]["bundle"], ctx.metas[cid]["id"]) for cid in ctx.visible_cids()}
    rows = []
    for row in read_log(persona_id, limit):
        bundles = [bundle for bundle in (row["bundle"] or "").split(",") if bundle in ctx.registry]
        ids = []
        if row["decision"] == "allowed":
            for ref in (row["concept_id"] or "").split(","):
                bundle, separator, concept_id = ref.partition(":")
                if not separator:
                    bundle, concept_id = (bundles[0] if len(bundles) == 1 else ""), ref
                if (bundle, concept_id) in visible:
                    ids.append(ref)
        else:
            row["reason"] = "denied"
        row["query"] = None
        row["bundle"] = ",".join(bundles) or None
        row["concept_id"] = ",".join(ids) or None
        rows.append(row)
    return rows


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


# ---------------------------------------------------------------- UI views (REST only)


@_consistent_index
def account_view(persona_id: str | None, bundle: str) -> dict:
    """Customer situation for the UI: the persona's visible concepts of an account bundle,
    grouped by top-level folder. Folder order and titles come from the bundle's root index.md.
    Uses visibility only (not the agent's selection): the UI shows it before bundles are chosen."""
    ctx = Ctx(persona_id)
    b = ctx.resolve_bundle(bundle)
    mine = sorted((c for c in ctx.visible_cids() if b and ctx.metas[c]["bundle"] == b),
                  key=lambda c: ctx.metas[c]["id"])
    if not ctx.persona or b is None or ctx.registry[b].group != "account" or not mine:
        log_access(persona_id, "ui:account_view", bundle=bundle, decision="denied", reason="not_found")
        return dict(NOT_FOUND)
    order, titles = [], {}
    idx = ctx.registry[b].path / "index.md"
    if idx.is_file():
        for item in md.parse_index(idx.read_text(encoding="utf-8")):
            r = md.resolve_target("index", item["target"]) if item["kind"] == "entry" else None
            if r and r[0] == "folder" and r[1] and "/" not in r[1]:
                order.append(r[1])
                titles[r[1]] = (item["title"], item["description"])
    groups: dict[str, list[dict]] = {}
    now = datetime.now(timezone.utc)
    rows = {r["cid"]: r for r in ctx.conn.execute(
        f"SELECT cid, description, stale_after FROM concepts WHERE cid IN ({','.join('?' * len(mine))})", mine)}
    for cid in mine:
        m = ctx.metas[cid]
        folder = m["id"].split("/", 1)[0] if "/" in m["id"] else ""
        groups.setdefault(folder, []).append({
            "ref": _ref(b, m["id"]), "id": m["id"], "title": m["title"], "type": m["type"],
            "content": rows[cid]["description"], "sensitivity": m["sensitivity"],
            "stale": _is_stale(rows[cid]["stale_after"], now)})
    sections = []
    for folder in [f for f in order if f in groups] + sorted(f for f in groups if f not in order):
        title, desc = titles.get(folder, (folder or ctx.registry[b].title or b, ""))
        sections.append({"id": folder or "root", "title": title, "description": desc, "items": groups[folder]})
    log_access(persona_id, "ui:account_view", bundle=b, decision="allowed")
    return {"bundle_id": b, "title": ctx.registry[b].title or b, "sections": sections}


def concept_card(persona_id: str | None, ref: str) -> dict:
    """Compact concept metadata for UI tooltips (same visibility and selection as open_concept)."""
    c = open_concept(persona_id, None, ref)
    if "error" in c:
        return c
    fm = c["frontmatter"]
    text = md.plain_text(c["body"])
    return {"ref": c["ref"], "bundle": c["bundle"], "id": c["id"], "title": c["title"],
            "type": fm.get("type"), "sensitivity": fm.get("sensitivity"), "owner": fm.get("owner"),
            "maturity": fm.get("maturity"), "delivery_models": fm.get("delivery_models"),
            "description": fm.get("description"), "stale": c["stale"],
            "excerpt": text[:300] + ("…" if len(text) > 300 else "")}
