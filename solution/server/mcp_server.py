"""MCP facade (stdio) for OpenCode.

The persona is taken ONLY from the environment (PI_WORKSPACE=<persona>), never from tool
arguments or chat. Fallback: the name of the workspace folder the server was started in,
if that folder lives under solution/workspaces/.

Run:  PI_WORKSPACE=delphine /abs/path/solution/.venv/bin/python /abs/path/solution/server/mcp_server.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as FastMCP  # noqa: E402
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP  # noqa: E402

from server.pi_core import service  # noqa: E402
from server.pi_core.config import WORKSPACES_DIR  # noqa: E402


def _persona() -> str | None:
    p = os.environ.get("PI_WORKSPACE", "").strip()
    if p:
        return p
    cwd = Path.cwd().resolve()
    if cwd.parent == WORKSPACES_DIR.resolve() and not cwd.name.startswith("_"):
        return cwd.name
    return None


mcp = FastMCP(
    "proposal-intelligence",
    instructions=(
        "Knowledge bundles of 3C (account + portfolio). Only use these tools to access bundle data. "
        "Cite every fact as bundle:concept-id (the `ref` field). Results are already limited to the "
        "bundles the user selected and to what the user may see; if something is not found, say it "
        "is not documented in the selected bundles."
    ),
)


@mcp.tool()
def search(query: str, limit: int = 8, bundles: list[str] | None = None) -> dict:
    """Full-text search over the selected knowledge bundles (titles, descriptions, tags, bodies).

    Use short keyword queries (2-5 words); product names like 3C.RISEPath or SEQ-Master work as-is.
    Optional `bundles` narrows to some of the selected bundles (e.g. ["portfolio/sap"]).
    Returns ref (bundle:concept-id), title, type, sensitivity, stale flag, score and a snippet.
    """
    return service.search(_persona(), query, limit, bundles)


@mcp.tool()
def open_concept(bundle: str, id: str) -> dict:
    """Open one concept by bundle and concept ID (path without .md, e.g. bundle="portfolio/sap",
    id="items/rise-path"). A full ref "portfolio/sap:items/rise-path" in `id` also works; old
    paths (aliases) are resolved. Returns frontmatter (maturity, status, owner, sources, ...) and body.
    Relative links in the body point to other concepts of the same bundle."""
    return service.open_concept(_persona(), bundle, id)


@mcp.tool()
def get_links(bundle: str, id: str) -> dict:
    """Outgoing and incoming links of a concept (same bundle), to navigate related concepts."""
    return service.get_links(_persona(), bundle, id)


@mcp.tool()
def get_bundle_index(bundle: str, folder: str = "") -> dict:
    """Table of contents of a selected bundle (root or a sub-folder such as "items"):
    concept refs with one-line descriptions. Good starting point to explore a bundle."""
    return service.get_bundle_index(_persona(), bundle, folder)


@mcp.tool()
def list_bundles() -> list[dict]:
    """All registered bundles with description, owning team, size, freshness and whether they
    are currently selected for this agent. Only selected bundles are searchable."""
    return service.list_bundles(_persona())


@mcp.tool()
def suggest_bundles(topic: str) -> list[dict]:
    """Suggest bundles that fit a topic or need (also unselected ones), with example hits.
    Use it when the selected bundles do not cover a question, then ask the user before selecting."""
    return service.suggest_bundles(_persona(), topic)


@mcp.tool()
def select_bundles(bundles: list[str], mode: str = "add") -> dict:
    """Change which bundles this agent uses. mode: "add" (default), "remove" or "replace".
    Bundle ids like "portfolio/sap" or short names like "sap". Takes effect immediately."""
    return service.select_bundles(_persona(), bundles, mode)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
