"""Markdown / OKF parsing helpers (no persona logic here)."""
from __future__ import annotations

import posixpath
import re
from urllib.parse import unquote

import yaml

RESERVED = {"index.md", "log.md"}

FM_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)
# [text](target "optional title") ; images (![..](..)) are excluded by the lookbehind
LINK_RE = re.compile(r"(?<!!)\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\(\s*<?([^)\s>]+)>?(?:\s+[\"'][^\"']*[\"'])?\s*\)")
FOOTNOTE_DEF_RE = re.compile(
    r"^[ \t]{0,3}\[\^([^\]\n]+)\]:[ \t]*([^\n]*)"
    r"(?:(?:\n[ \t]*(?=\n))*\n(?: {4}|\t)[^\n]*)*",
    re.M,
)
FOOTNOTE_REF_RE = re.compile(r"\[\^([^\]]+)\](?!:)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def parse_frontmatter(text: str) -> tuple[dict, str]:
    m = FM_RE.match(text)
    if not m:
        return {}, text
    try:
        fm = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        fm = {}
    if not isinstance(fm, dict):
        fm = {}
    return fm, text[m.end():]


def norm_ref(ref: str) -> str:
    """Normalise a concept reference: strip slashes, '.md', case, backslashes."""
    s = unquote(str(ref)).strip().strip("'\"").replace("\\", "/")
    s = s.split("#", 1)[0].split("?", 1)[0]
    while s.startswith("./"):
        s = s[2:]
    s = s.lstrip("/")
    if s.lower().endswith(".md"):
        s = s[:-3]
    return s.strip("/").lower()


def slugify(s: str) -> str:
    """'IT Supplier Policy Exposure' -> 'it-supplier-policy-exposure'; keeps '/' segments."""
    parts = []
    for seg in s.split("/"):
        seg = re.sub(r"[^a-z0-9]+", "-", seg.lower()).strip("-")
        if seg:
            parts.append(seg)
    return "/".join(parts)


def resolve_target(src_id: str, target: str) -> tuple[str, str] | None:
    """Resolve a relative markdown link target from concept `src_id`.

    Returns (kind, path) with kind 'concept' (path = concept id) or 'folder',
    or None for external / out-of-bundle / anchor-only links.
    """
    t = unquote(target.strip())
    if not t or t.startswith("#") or SCHEME_RE.match(t):
        return None
    t = t.split("#", 1)[0].split("?", 1)[0]
    if not t:
        return None
    base = "" if t.startswith("/") else posixpath.dirname(src_id)
    p = posixpath.normpath(posixpath.join(base, t.lstrip("/")))
    if p.startswith("..") or p == ".":
        return ("folder", "") if p == "." else None
    if p.lower().endswith(".md"):
        p = p[:-3]
        if posixpath.basename(p) == "index":
            return ("folder", posixpath.dirname(p))
        return ("concept", p)
    if t.endswith("/") or "." not in posixpath.basename(p):
        return ("folder", p)
    return None


def strip_footnote_defs(body: str) -> str:
    return FOOTNOTE_DEF_RE.sub("", body)


def plain_text(md: str) -> str:
    """Markdown -> plain text for snippets."""
    t = LINK_RE.sub(lambda m: m.group(1), md)
    t = FOOTNOTE_DEF_RE.sub("", t)
    t = FOOTNOTE_REF_RE.sub("", t)
    t = re.sub(r"^#{1,6}\s*", "", t, flags=re.M)
    t = re.sub(r"^\s*[-*+]\s+", "", t, flags=re.M)
    t = re.sub(r"^\s*\|?[-:| ]{3,}\|?\s*$", "", t, flags=re.M)
    t = t.replace("|", " ").replace("**", "").replace("__", "").replace("`", "")
    return re.sub(r"\s+", " ", t).strip()


def log_latest(log_text: str) -> str | None:
    m = re.search(r"^##\s+(\d{4}-\d{2}-\d{2})", log_text, re.M)
    return m.group(1) if m else None


INDEX_ENTRY_RE = re.compile(r"^\s*[*-]\s+\[([^\]]+)\]\(([^)]+)\)\s*(?:[-–—:]\s*(.*))?$")


def parse_index(text: str) -> list[dict]:
    """Parse an OKF index.md into a flat list of {'kind': 'heading'|'entry'|'text', ...}."""
    _, body = parse_frontmatter(text)
    out: list[dict] = []
    for line in body.splitlines():
        if not line.strip():
            continue
        h = re.match(r"^(#{1,6})\s+(.*)$", line)
        if h:
            out.append({"kind": "heading", "level": len(h.group(1)), "text": h.group(2).strip()})
            continue
        e = INDEX_ENTRY_RE.match(line)
        if e:
            out.append({"kind": "entry", "title": e.group(1), "target": e.group(2),
                        "description": (e.group(3) or "").strip()})
            continue
        out.append({"kind": "text", "text": line})
    return out
