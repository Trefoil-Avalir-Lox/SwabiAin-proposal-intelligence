"""Check finished outputs (HTML/Markdown) before they leave the workspace.

Checks, all driven by the index, the policy and config/output_rules.yaml:
1. every citation `bundle:concept-id` exists in the index (aliases resolved), else "invented_source"
2. audience: cited concepts must have an allowed sensitivity, else "sensitivity_not_allowed"
3. copied text: 8-word shingles of the document against the texts of forbidden concepts
   (copy_check_sensitivity of the audience, and everything the persona may not see).
   Shingles that also occur in an allowed concept or in an allow-list file don't count.
4. persona: citations of concepts that policy.visible() denies -> "hidden_source"
5. placeholders left from a template (patterns in output_rules.yaml) -> "placeholder"
6. coverage (optional, with the agent's decomposition): every requirement ID appears in the
   document -> else "uncovered_requirement"; a requirement whose section cites no source -> warning

Two modes:
- reveal_hidden=True  (CLI, operator): hidden concepts are named in the report.
- reveal_hidden=False (MCP, persona-bound): a hidden citation looks exactly like an invented
  one and copied hidden text is reported without concept ID, so the check can't be used to
  probe what exists.
"""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import decomposition as dec
from . import indexer, md
from . import workspace as ws
from .config import CONFIG_DIR, db_path, load_bundles
from .log import log_access

RULES_FILE = CONFIG_DIR / "output_rules.yaml"
WORD_RE = re.compile(r"\w+", re.U)
_TAG_RE = re.compile(r"<!--.*?-->|<[^>]*>", re.S)
_ENTITY_RE = re.compile(r"&(?:#\d+|#x[0-9a-fA-F]+|\w+);")
INVENTED_DETAIL = "Not in the index or not accessible to you. Cite only refs returned by search/open_concept."

_shingle_cache: dict = {"key": None, "sets": None}


class OutputCheckError(ValueError):
    """Bad request (unknown audience, path outside output/, unreadable file)."""


def load_rules() -> dict:
    return yaml.safe_load(RULES_FILE.read_text(encoding="utf-8")) or {}


# ---------------------------------------------------------------- text helpers


def visible_text(raw: str, is_html: bool) -> str:
    """Text as a reader sees it. Offsets (and so line numbers) stay identical to `raw`."""
    if not is_html:
        return raw
    blank = lambda m: re.sub(r"[^\n]", " ", m.group())  # noqa: E731
    text = _TAG_RE.sub(blank, raw)
    return _ENTITY_RE.sub(lambda m: html.unescape(m.group()).ljust(len(m.group()))[: len(m.group())], text)


def _words(text: str) -> list[tuple[str, int]]:
    return [(m.group().casefold(), m.start()) for m in WORD_RE.finditer(text)]


def _shingles(words: list[str], n: int) -> list[int]:
    return [hash(tuple(words[i:i + n])) for i in range(len(words) - n + 1)]


def _line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _excerpt(text: str, start: int, end: int, limit: int = 160) -> str:
    s = re.sub(r"\s+", " ", text[start:end]).strip()
    return s if len(s) <= limit else s[:limit].rstrip() + "…"


def _concept_shingle_sets(conn, n: int) -> dict[int, frozenset[int]]:
    key = (str(db_path()), indexer.index_version(conn), n)
    if _shingle_cache["key"] != key:
        sets = {}
        for cid, desc, body in conn.execute("SELECT cid, description, body FROM concepts"):
            words = [w for w, _ in _words(f"{desc or ''}\n{md.plain_text(body or '')}")]
            sets[cid] = frozenset(_shingles(words, n))
        _shingle_cache.update(key=key, sets=sets)
    return _shingle_cache["sets"]


def _citation_re(group_names: list[str]) -> re.Pattern:
    groups = "|".join(sorted({re.escape(g) for g in group_names}, key=len, reverse=True))
    return re.compile(rf"(?<![\w/.-])((?:{groups})/[a-z0-9][a-z0-9_-]*):([A-Za-z0-9_][A-Za-z0-9_./-]*)")


# ---------------------------------------------------------------- core


@dataclass
class Report:
    source: str
    audience: str
    persona: str | None
    citations: int = 0
    errors: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"file": self.source, "audience": self.audience, "persona": self.persona,
                "ok": not self.errors, "citations": self.citations,
                "errors": self.errors, "warnings": self.warnings}


def check_text(raw: str, *, source: str = "<text>", is_html: bool | None = None, audience: str | None = None,
               persona_id: str | None = None, reveal_hidden: bool = True,
               allow_texts: list[str] | None = None, requirements: list[str] | None = None) -> dict:
    from . import service  # late import: service imports a lot

    rules = load_rules()
    audience = audience or rules.get("default_audience", "internal")
    aud = (rules.get("audiences") or {}).get(audience)
    if aud is None:
        raise OutputCheckError(f"unknown audience {audience!r}; use one of {sorted(rules.get('audiences') or {})}")
    allowed_sens = set(aud.get("allowed_sensitivity") or [])
    copy_sens = set(aud.get("copy_check_sensitivity") or [])
    n = int(rules.get("shingle_size", 8))
    if is_html is None:
        is_html = source.lower().endswith((".html", ".htm")) or raw.lstrip().startswith("<")

    indexer.ensure_fresh()
    ctx = service.Ctx(persona_id)
    if persona_id and ctx.persona is None:
        raise OutputCheckError(f"unknown persona {persona_id!r}")
    conn = ctx.conn
    report = Report(source, audience, persona_id)
    text = visible_text(raw, is_html)

    def hidden(cid: int) -> bool:
        return bool(persona_id) and not ctx.vis.get(cid, (False, ""))[0]

    # 1 + 2 + 4: citations ------------------------------------------------
    groups = sorted({b.id.split("/", 1)[0] for b in load_bundles()})
    for m in _citation_re(groups).finditer(text):
        bundle, ref = m.group(1), m.group(2).rstrip(".-/")
        end = m.start(2) + len(ref)
        report.citations += 1
        where = {"line": _line(text, m.start()), "excerpt": text[m.start():end]}
        canon = None
        if bundle in ctx.registry:
            canon, _ = ctx.resolve_concept(bundle, ref)
        cid = ctx.cid_of(bundle, canon) if canon else None
        if cid is None or (hidden(cid) and not reveal_hidden):
            report.errors.append({"type": "invented_source", **where, "detail": INVENTED_DETAIL})
            continue
        canon_ref = f"{bundle}:{canon}"
        if hidden(cid):
            report.errors.append({"type": "hidden_source", **where, "ref": canon_ref,
                                  "detail": f"{persona_id} may not see this concept ({ctx.vis[cid][1]})."})
            continue
        sens = ctx.metas[cid]["sensitivity"]
        if sens not in allowed_sens:
            report.errors.append({"type": "sensitivity_not_allowed", **where, "ref": canon_ref,
                                  "detail": f"{sens} source in a {audience} document "
                                            f"(allowed: {', '.join(sorted(allowed_sens))})."})
        if canon != md.norm_ref(ref):
            report.warnings.append({"type": "alias", **where, "ref": canon_ref,
                                    "detail": "Old path; cite the current ID."})

    # 3: copied text --------------------------------------------------------
    forbidden = {cid for cid, meta in ctx.metas.items()
                 if meta["sensitivity"] in copy_sens or hidden(cid)}
    if forbidden:
        sets = _concept_shingle_sets(conn, n)
        words = _words(text)
        doc = _shingles([w for w, _ in words], n)
        doc_set = set(doc)
        hits: dict[int, set[int]] = {}
        for cid in forbidden:
            for h in doc_set & sets[cid]:
                hits.setdefault(h, set()).add(cid)
        if hits:
            allowed = {cid for cid in ctx.metas if cid not in forbidden}
            for cid in allowed:
                for h in list(hits.keys() & sets[cid]):
                    del hits[h]
            for t in allow_texts or []:
                for h in set(_shingles([w for w, _ in _words(t)], n)) & hits.keys():
                    del hits[h]
        # merge consecutive matching shingles into spans
        spans: list[list] = []  # [first_word, last_word, cids]
        for i, h in enumerate(doc):
            if h not in hits:
                continue
            if spans and i <= spans[-1][1] + 1:
                spans[-1][1] = i + n - 1
                spans[-1][2] |= hits[h]
            else:
                spans.append([i, i + n - 1, set(hits[h])])
        for first, last, cids in spans:
            start, end = words[first][1], words[last][1] + len(words[last][0])
            shown = sorted(f"{ctx.metas[c]['bundle']}:{ctx.metas[c]['id']}" for c in cids
                           if reveal_hidden or not hidden(c))
            is_hidden = all(hidden(c) for c in cids)
            err = {"type": "copied_hidden" if is_hidden else "copied_confidential",
                   "line": _line(text, start), "excerpt": _excerpt(text, start, end),
                   "words": last - first + 1}
            if shown:
                err["refs"] = shown
            err["detail"] = ("Passage matches a source you may not use; rewrite it in your own words."
                             if is_hidden else
                             f"Passage copied word-for-word from a source not allowed for a {audience} document.")
            report.errors.append(err)

    # 5: placeholders ------------------------------------------------------
    for pattern in rules.get("placeholder_patterns") or []:
        for m in re.finditer(pattern, text):
            report.errors.append({"type": "placeholder", "line": _line(text, m.start()),
                                  "excerpt": _excerpt(text, m.start(), m.end()),
                                  "detail": "Template placeholder left; fill it or remove the section."})

    # 6: coverage of the request's requirements ------------------------------
    if requirements:
        _check_coverage(text, requirements, _citation_re(groups), report)

    if report.citations == 0:
        report.warnings.append({"type": "no_citations", "detail": "No bundle:concept-id citations found."})
    return report.as_dict()


def _id_re(rid: str) -> re.Pattern:
    return re.compile(rf"(?<![\w-]){re.escape(rid)}(?![\w]|-\w|\.\d)")


def _check_coverage(text: str, requirements: list[str], cite_re: re.Pattern, report: Report) -> None:
    """Each requirement ID must appear; the text from an ID to the next ID should cite a source."""
    hits = []
    for rid in dict.fromkeys(requirements):
        found = [m.start() for m in _id_re(rid).finditer(text)]
        if not found:
            report.errors.append({"type": "uncovered_requirement", "id": rid,
                                  "detail": f"{rid} from the decomposition is not answered in this document."})
        hits += [(pos, rid) for pos in found]
    hits.sort()
    sourced = set()
    for i, (pos, rid) in enumerate(hits):
        end = hits[i + 1][0] if i + 1 < len(hits) else len(text)
        if cite_re.search(text, pos, min(end, pos + 3000)):
            sourced.add(rid)
    for rid in dict.fromkeys(r for _, r in hits):
        if rid not in sourced:
            report.warnings.append({"type": "requirement_without_citation", "id": rid,
                                    "detail": f"No bundle:concept-id citation next to {rid}."})


def check_path(path: Path, **kwargs) -> list[dict]:
    """Check one file or every supported file under a folder (CLI entry point)."""
    rules = load_rules()
    types = tuple(rules.get("file_types") or [".html", ".md"])
    path = Path(path)
    files = sorted(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in types) if path.is_dir() else [path]
    if not files:
        raise OutputCheckError(f"no {', '.join(types)} files under {path}")
    return [check_text(_read(f, rules), source=str(f), **kwargs) for f in files]


def _read(f: Path, rules: dict) -> str:
    if not f.is_file():
        raise OutputCheckError(f"not a file: {f}")
    if f.stat().st_size > int(rules.get("max_file_bytes", 5_000_000)):
        raise OutputCheckError(f"file too large: {f}")
    return f.read_text(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------- workspace (MCP)


def _output_dir(persona: dict) -> Path:
    return ws.workspace_path(persona) / "output"


def resolve_output_file(persona: dict, file: str) -> Path:
    """Map a tool argument to a path inside the persona's output/ folder, or raise."""
    return resolve_workspace_file(persona, "output", file)


def resolve_workspace_file(persona: dict, folder: str, file: str) -> Path:
    """Map a tool argument to a path inside input/ or output/ of the persona's workspace, or raise."""
    if folder not in ("input", "output"):
        raise OutputCheckError("path_not_allowed")
    raw = (file or "").strip().replace("\\", "/")
    if raw.startswith(folder + "/"):
        raw = raw[len(folder) + 1:]
    parts = [p for p in raw.split("/") if p not in ("", ".")]
    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw) or any(p == ".." for p in parts) or "\0" in raw:
        raise OutputCheckError("path_not_allowed")
    root = ws.workspace_path(persona) / folder
    target = root.joinpath(*parts)
    try:
        real_root = root.resolve(strict=True)
        real = target.resolve(strict=True)
    except (FileNotFoundError, OSError):
        raise OutputCheckError("not_found")
    if real != real_root.joinpath(*parts) or not real.is_relative_to(real_root):
        raise OutputCheckError("path_not_allowed")  # symlinks or escapes
    return real


def check_workspace_output(persona_id: str | None, file: str, audience: str | None = None,
                           decomposition: str = "") -> dict:
    """MCP entry point: only files under output/ of the current persona's workspace."""
    from . import policy

    persona = policy.get_persona(persona_id)
    if persona is None:
        return {"error": "unknown_persona", "detail": "No persona/workspace configured."}
    rules = load_rules()
    try:
        path = resolve_output_file(persona, file)
        root = _output_dir(persona).resolve()
        types = tuple(rules.get("file_types") or [])
        files = ([p for p in sorted(path.rglob("*")) if p.is_file() and p.suffix.lower() in types
                  and p.resolve().is_relative_to(root)] if path.is_dir() else [path])
        if not files or any(f.suffix.lower() not in types for f in files):
            raise OutputCheckError("unsupported_file")
        allow = _input_texts(persona, rules)
        requirements = None
        if decomposition:
            try:
                plan = json.loads(_read(resolve_output_file(persona, decomposition), rules))
            except ValueError:
                raise OutputCheckError("decomposition_invalid")
            requirements = dec.requirement_ids(plan) if isinstance(plan, dict) else []
        reports = []
        for f in files:
            r = check_text(_read(f, rules), source=f.relative_to(root.parent).as_posix(), audience=audience,
                           persona_id=persona_id, reveal_hidden=False, allow_texts=allow,
                           requirements=requirements)
            reports.append(r)
    except OutputCheckError as e:
        log_access(persona_id, "check_output", query=file, decision="denied", reason=str(e)[:80])
        code = str(e) if str(e) in ("path_not_allowed", "not_found", "unsupported_file",
                                    "decomposition_invalid") else "invalid_request"
        detail = {"path_not_allowed": "Only files inside output/ of this workspace can be checked.",
                  "decomposition_invalid": "The decomposition file is not valid JSON.",
                  "not_found": "No such file in output/.",
                  "unsupported_file": f"Supported: {', '.join(rules.get('file_types') or [])}."}.get(code, str(e))
        return {"error": code, "detail": detail}
    for r in reports:
        log_access(persona_id, "check_output", query=r["file"], decision="allowed",
                   reason=f"{r['audience']}:{'ok' if r['ok'] else str(len(r['errors'])) + '_errors'}")
    return {"ok": all(r["ok"] for r in reports), "files": [_compact(r) for r in reports]}


def _compact(r: dict) -> dict:
    out = {"file": r["file"], "audience": r["audience"], "ok": r["ok"], "citations": r["citations"]}
    if r["errors"]:
        out["errors"] = r["errors"][:50]
        if len(r["errors"]) > 50:
            out["more_errors"] = len(r["errors"]) - 50
    if r["warnings"]:
        out["warnings"] = r["warnings"][:20]
    return out


def _input_texts(persona: dict, rules: dict) -> list[str]:
    """Texts the user supplied in input/ (e.g. the RfP): quoting them is never a leak."""
    root = ws.workspace_path(persona) / "input"
    if not root.is_dir():
        return []
    out = []
    types = tuple(rules.get("file_types") or [])
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in types and p.resolve().is_relative_to(root.resolve()):
            out.append(visible_text(_read(p, rules), p.suffix.lower() in (".html", ".htm")))
    return out


# ---------------------------------------------------------------- decomposition (MCP)


def check_workspace_decomposition(persona_id: str | None, file: str, request: str = "") -> dict:
    """MCP entry point: compare output/<file> with the target read from input/<request>.

    request "" = the only file in input/, or no comparison (free text) if input/ is empty.
    Reads only the persona's own input/ and output/; no bundle data is involved.
    """
    from . import policy

    persona = policy.get_persona(persona_id)
    if persona is None:
        return {"error": "unknown_persona", "detail": "No persona/workspace configured."}
    rules = load_rules()
    types = tuple(rules.get("file_types") or [])
    try:
        path = resolve_output_file(persona, file or "01-decomposition.json")
        try:
            plan = json.loads(_read(path, rules))
        except ValueError:
            raise OutputCheckError("decomposition_invalid")
        request_text, request_name = None, "free text"
        if request:
            req = resolve_workspace_file(persona, "input", request)
        else:
            root = ws.workspace_path(persona) / "input"
            files = [p for p in sorted(root.glob("*")) if p.is_file() and p.suffix.lower() in types] \
                if root.is_dir() else []
            if len(files) > 1:
                return {"error": "request_ambiguous",
                        "detail": "Several files in input/; pass request=<file name>.",
                        "files": [p.name for p in files]}
            req = files[0] if files else None
        if req is not None:
            if req.suffix.lower() not in types:
                raise OutputCheckError("unsupported_file")
            request_text = visible_text(_read(req, rules), req.suffix.lower() in (".html", ".htm"))
            request_name = "input/" + req.name
    except OutputCheckError as e:
        code = str(e) if str(e) in ("path_not_allowed", "not_found", "unsupported_file",
                                    "decomposition_invalid") else "invalid_request"
        log_access(persona_id, "check_decomposition", query=file, decision="denied", reason=code)
        return {"error": code, "detail": {"decomposition_invalid": "The decomposition file is not valid JSON.",
                                          "not_found": "No such file in input/ or output/."}.get(code, code)}
    result = dec.check(plan, request_text)
    log_access(persona_id, "check_decomposition", query=file, decision="allowed",
               reason="ok" if result["ok"] else f"{len(result['errors'])}_errors")
    return {"request": request_name, **result}
