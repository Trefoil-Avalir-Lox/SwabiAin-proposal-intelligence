"""Filter structured references before indexing or returning concept content.

Input `concept` (built by service.py):
    {bundle, id, title, body, frontmatter: dict,
     link_map:   {raw_link_target: dst_id},          # resolved links of this concept
     refs:       [{kind: 'source'|'footnote', key, dst, label}],
     target_meta:{dst_id: concept_meta incl. title}}  # metas of every referenced target

Hidden references are removed with their labels. The target IDs are returned for internal auditing.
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
        target = m.group(2)
        dst = link_map.get(target)
        if dst and hidden(dst):
            redactions.append(dst)
            return ""
        return m.group(0)

    body = md.LINK_RE.sub(_link, concept.get("body") or "")

    hidden_keys = set()
    hidden_sources = set()
    source_position = 0
    for r in concept.get("refs") or []:
        if hidden(r["dst"]):
            if r["key"]:
                hidden_keys.add(str(r["key"]))
            if r["kind"] == "source":
                hidden_sources.add(source_position)
            redactions.append(r["dst"])
        if r["kind"] == "source":
            source_position += 1
    if hidden_keys:
        body = md.FOOTNOTE_DEF_RE.sub(lambda m: "" if m.group(1) in hidden_keys else m.group(0), body)
        body = md.FOOTNOTE_REF_RE.sub(lambda m: "" if m.group(1) in hidden_keys else m.group(0), body)
    out["body"] = re.sub(r"\n{3,}", "\n\n", body)

    fm = dict(concept.get("frontmatter") or {})
    if isinstance(fm.get("sources"), list):
        fm["sources"] = [s for index, s in enumerate(fm["sources"]) if index not in hidden_sources]
    out["frontmatter"] = fm
    out["redactions"] = sorted(set(redactions))
    return out
