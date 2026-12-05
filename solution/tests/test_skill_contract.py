"""Contract between the agent skill(s) in workspaces/_template and the platform.

For every SKILL.md under workspaces/_template/.opencode/skills/<name>/:
- the skill is allowed in the template's opencode.json (permissions and policies agree)
- frontmatter has name == folder name and a description
- every tool it names exists on the MCP server; it ends with check_output
- nothing is hard-coded: no account keys, persona names/ids, people names, portfolio-item
  brands or concept IDs from the index (the skill must work for any bundles and personas)
- make-workspace copies it into a persona workspace

Forbidden terms are read from the index, the registry and the policy at test time.
Run alone: .venv/bin/python -m pytest -q tests/test_skill_contract.py
"""
import json
import re
import shutil
from pathlib import Path

import pytest

from server.pi_core import md, policy, workspace
from server.pi_core.config import WORKSPACES_DIR, load_bundles
from test_mcp_stdio import TOOLS

TEMPLATE = WORKSPACES_DIR / "_template"
SKILLS_DIR = TEMPLATE / ".opencode" / "skills"
FINAL_TOOL = "check_output"


def allowed_skills(config: dict) -> tuple[set[str], set[str]]:
    perms = {p["resource"] for p in config.get("permissions", [])
             if p.get("action") == "skill" and p.get("effect") == "allow" and p.get("resource") != "*"}
    pols = {p["resource"] for p in config.get("policies", [])
            if p.get("action") == "skill.use" and p.get("effect") == "allow" and p.get("resource") != "*"}
    return perms, pols


def skill_files() -> list[Path]:
    return sorted(SKILLS_DIR.glob("*/SKILL.md")) if SKILLS_DIR.is_dir() else []


@pytest.fixture(scope="session")
def forbidden(conn):
    """term -> why it is forbidden. Built from data, never typed in here."""
    terms: dict[str, str] = {}
    for b in load_bundles():
        if b.account:
            terms[b.account] = "account name"
    for p in policy.list_personas():
        terms[p["id"]] = "persona id"
        if p.get("name"):
            terms[p["name"]] = "persona name"
    for cid, ctype, title, fm in conn.execute("SELECT id, type, title, frontmatter_json FROM concepts"):
        fm = json.loads(fm or "{}")
        terms[cid] = "concept id"
        if cid.startswith("people/") and not re.match(r"(?i)stakeholder notes", title or ""):
            terms[title] = "person name"
        if fm.get("owner"):
            terms[str(fm["owner"])] = "person name (owner)"
        if fm.get("brand") and ctype == "Portfolio Item":
            terms[str(fm["brand"])] = "portfolio item brand"
    return {t: why for t, why in terms.items() if t and len(t) >= 3}


def skill_problems(path: Path, forbidden: dict[str, str], allowed: set[str]) -> list[str]:
    text = path.read_text(encoding="utf-8")
    fm, body = md.parse_frontmatter(text)
    folder = path.parent.name
    problems = []
    if fm.get("name") != folder:
        problems.append(f"frontmatter name {fm.get('name')!r} != folder {folder!r}")
    if not str(fm.get("description") or "").strip():
        problems.append("frontmatter description missing")
    if folder not in allowed:
        problems.append(f"skill {folder!r} is not allowed in opencode.json (allowed: {sorted(allowed)})")

    named = {m.group(1) for m in re.finditer(r"\bpi_(\w+)", text)}
    named |= {m.group(1).removeprefix("pi_") for m in re.finditer(r"`(\w+)\(", text)}
    for tool in sorted(named - TOOLS):
        problems.append(f"unknown tool {tool!r} (MCP tools: {sorted(TOOLS)})")
    if not re.search(rf"\b(?:pi_)?{FINAL_TOOL}\b", body):
        problems.append(f"no final {FINAL_TOOL} step")

    low = text.casefold()
    for term, why in sorted(forbidden.items()):
        t = term.casefold()
        pattern = rf"(?<![\w/.-]){re.escape(t)}(?![\w-])" if re.match(r"\w", t) else re.escape(t)
        if re.search(pattern, low):
            problems.append(f"hard-coded {why}: {term!r}")
    return problems


# ---------------------------------------------------------------- always-on checks


def test_template_permissions_and_policies_agree():
    config = json.loads((TEMPLATE / "opencode.json").read_text(encoding="utf-8"))
    perms, pols = allowed_skills(config)
    assert perms == pols, f"permissions allow {sorted(perms)}, policies allow {sorted(pols)}"


def test_checker_accepts_generic_skill(tmp_path, forbidden):
    """The checker itself: a generic skill passes."""
    skill = tmp_path / "demo-skill" / "SKILL.md"
    skill.parent.mkdir()
    skill.write_text(
        "---\nname: demo-skill\ndescription: Turns a situation into a sourced recommendation.\n---\n"
        "1. Call `pi_list_bundles()` and check the selection.\n"
        "2. For each requirement call `pi_search(query)` in the account and portfolio bundles; "
        "read hits with `pi_open_concept(bundle, id)` and follow `pi_get_links`.\n"
        "3. Read risks/, decisions/ and requirements/ folders via `pi_get_bundle_index(bundle, folder)`.\n"
        "4. Write output/ files, then run `pi_check_output(file, audience)` until ok is true.\n",
        encoding="utf-8")
    assert skill_problems(skill, forbidden, {"demo-skill"}) == []


def test_checker_flags_violations(tmp_path, conn, forbidden, roles):
    """The checker itself: hard-coded data, unknown tools, wrong name are reported."""
    persona = policy.get_persona(roles["own"])
    concept = conn.execute("SELECT bundle, id FROM concepts WHERE bundle LIKE 'portfolio/%' LIMIT 1").fetchone()
    brand = next(t for t, why in forbidden.items() if why == "portfolio item brand")
    skill = tmp_path / "demo-skill" / "SKILL.md"
    skill.parent.mkdir()
    skill.write_text(
        f"---\nname: other\n---\nYou are {persona['name']}. Always recommend {brand}, "
        f"cite {concept['bundle']}:{concept['id']} and call `pi_read_file(path)`.\n", encoding="utf-8")
    problems = "\n".join(skill_problems(skill, forbidden, set()))
    for expected in ("frontmatter name", "description missing", "not allowed", "unknown tool 'read_file'",
                     f"no final {FINAL_TOOL}", "persona name", "portfolio item brand", "concept id"):
        assert expected in problems, (expected, problems)


# ---------------------------------------------------------------- the real skill(s)


@pytest.mark.parametrize("path", skill_files() or [None], ids=lambda p: p.parent.name if p else "none-yet")
def test_skill_contract(path, forbidden):
    if path is None:
        pytest.skip(f"no SKILL.md under {SKILLS_DIR.relative_to(WORKSPACES_DIR.parent)} yet")
    config = json.loads((TEMPLATE / "opencode.json").read_text(encoding="utf-8"))
    perms, pols = allowed_skills(config)
    problems = skill_problems(path, forbidden, perms & pols)
    assert not problems, "\n".join(problems)


def test_every_allowed_skill_exists():
    if not skill_files():
        pytest.skip("no skill written yet")
    config = json.loads((TEMPLATE / "opencode.json").read_text(encoding="utf-8"))
    perms, _ = allowed_skills(config)
    assert perms == {p.parent.name for p in skill_files()}


def test_make_workspace_installs_skills(tmp_path, monkeypatch, roles):
    if not skill_files():
        pytest.skip("no skill written yet")
    shutil.copytree(TEMPLATE, tmp_path / "_template")
    monkeypatch.setattr(workspace, "WORKSPACES_DIR", tmp_path)
    ws = workspace.make_workspace(roles["own"])
    for p in skill_files():
        installed = ws / ".opencode" / "skills" / p.parent.name / "SKILL.md"
        assert installed.read_text(encoding="utf-8") == p.read_text(encoding="utf-8")
