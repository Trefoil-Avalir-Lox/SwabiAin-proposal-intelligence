"""End-to-end over MCP stdio, the way OpenCode talks to the server."""
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).resolve().parents[1] / "server" / "mcp_server.py"
TOOLS = {"search", "open_concept", "get_links", "get_bundle_index", "list_bundles", "suggest_bundles",
         "select_bundles", "check_output", "check_decomposition", "get_preferences"}


def _payload(res):
    sc = res.structured_content
    if sc is not None:
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
    return json.loads(res.content[0].text)


async def _run(persona):
    env = {**os.environ, "PI_WORKSPACE": persona}
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)], env=env)
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            names = {t.name for t in (await s.list_tools()).tools}
            hits = _payload(await s.call_tool("search", {"query": "3C.RISEPath"}))
            first = hits["results"][0]
            opened = _payload(await s.call_tool("open_concept", {"bundle": first["bundle"], "id": first["id"]}))
            bundles = _payload(await s.call_tool("list_bundles", {}))
            return names, hits, opened, bundles


def test_mcp_stdio_roundtrip(indexed, roles):
    names, hits, opened, bundles = asyncio.run(_run(roles["own"]))
    assert TOOLS <= names
    assert hits["results"]
    assert opened["id"] == hits["results"][0]["id"] and opened["body"]
    assert len(bundles) >= 9


async def _open_concepts(persona, bundle, concept_ids):
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER)],
        env={**os.environ, "PI_WORKSPACE": persona},
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()
            return [
                _payload(await session.call_tool("open_concept", {"bundle": bundle, "id": cid}))
                for cid in concept_ids
            ]


def test_mcp_enforces_account_policy(conn, roles):
    bundle = roles["bundle"]
    rows = conn.execute(
        "SELECT id, sensitivity FROM concepts WHERE bundle = ? ORDER BY id", (bundle,)
    ).fetchall()
    examples = {}
    for row in rows:
        category = (row["sensitivity"], row["id"].startswith("glossary/"))
        examples.setdefault(category, row["id"])
    concept_ids = [
        examples[("public", False)],
        examples[("internal", True)],
        examples[("internal", False)],
        examples[("confidential", False)],
    ]

    own = asyncio.run(_open_concepts(roles["own"], bundle, concept_ids))
    foreign = asyncio.run(_open_concepts(roles["foreign"], bundle, concept_ids))
    assert [concept["id"] for concept in own] == concept_ids
    assert [concept["id"] for concept in foreign[:2]] == concept_ids[:2]
    assert [concept["error"] for concept in foreign[2:]] == ["not_found", "not_found"]
