"""Structural redaction — baseline by P1, to be hardened/replaced by P3.

Input `concept` (built by service.py):
    {bundle, id, title, body, frontmatter: dict,
     link_map:   {raw_link_target: dst_id},          # resolved links of this concept
     refs:       [{kind: 'source'|'footnote', key, dst, label}],
     target_meta:{dst_id: concept_meta incl. title}}  # metas of every referenced target

Removes every reference to a concept the persona may not see:
- markdown links -> link text only; dropped entirely if text == hidden title
- footnote markers + definitions pointing to hidden concepts
- frontmatter `sources` entries pointing to hidden concepts
Adds `redactions`: list of hidden target ids (for the access log, never for output).
"""
from __future__ import annotations

import copy
import re

from . import md


def redact(persona, concept: dict, visible_fn) -> dict:
    out = copy.copy(concept)
    metas = concept.get("target_meta") or {}
    hidden_cache: dict[str, bool] = {}

    def hidden(dst: str | None) -> bool:
        if not dst:
            return False
        if dst not in hidden_cache:
            meta = metas.get(dst)
            hidden_cache[dst] = True if meta is None else not visible_fn(persona, meta)[0]
        return hidden_cache[dst]

    redactions: list[str] = []
    link_map = concept.get("link_map") or {}

    def _link(m):
        text, target = m.group(1), m.group(2)
        dst = link_map.get(target)
        if dst and hidden(dst):
            redactions.append(dst)
            title = (metas.get(dst) or {}).get("title") or ""
            return "" if text.strip().lower() == title.strip().lower() else text
        return m.group(0)

    body = md.LINK_RE.sub(_link, concept.get("body") or "")

    hidden_keys = set()
    for r in concept.get("refs") or []:
        if r.get("kind") in ("footnote", "source") and r.get("key") and hidden(r.get("dst")):
            hidden_keys.add(str(r["key"]))
            redactions.append(r["dst"])
    if hidden_keys:
        body = md.FOOTNOTE_DEF_RE.sub(lambda m: "" if m.group(1) in hidden_keys else m.group(0), body)
        body = md.FOOTNOTE_REF_RE.sub(lambda m: "" if m.group(1) in hidden_keys else m.group(0), body)
    out["body"] = re.sub(r"\n{3,}", "\n\n", body)

    fm = dict(concept.get("frontmatter") or {})
    if isinstance(fm.get("sources"), list):
        src_dst = {str(r.get("key")): r.get("dst") for r in concept.get("refs") or [] if r.get("kind") == "source"}
        kept = []
        for s in fm["sources"]:
            key = str(s.get("id")) if isinstance(s, dict) else None
            if key is not None and hidden(src_dst.get(key)):
                continue
            kept.append(s)
        fm["sources"] = kept
    out["frontmatter"] = fm
    out["redactions"] = sorted(set(redactions))
    return out
