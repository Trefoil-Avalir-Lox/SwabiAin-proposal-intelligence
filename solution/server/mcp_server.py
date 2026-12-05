"""MCP facade (stdio) for OpenCode.

The persona is taken from PI_WORKSPACE and must be registered before the server starts.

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

from server.pi_core import policy, service  # noqa: E402


def _persona() -> str | None:
    return os.environ.get("PI_WORKSPACE", "").strip() or None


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


@mcp.tool()
def get_preferences() -> dict:
    """The current user's settings from the UI: `language` (code) and `language_name` for chat
    answers and internal documents, plus the user's own name, role and team. Customer-facing
    documents use the language the customer's request asks for, not this setting."""
    return service.get_preferences(_persona())


@mcp.tool()
def check_output(file: str, audience: str = "internal", decomposition: str = "") -> dict:
    """Final check of a finished document in output/, run before handing it over.

    file: path inside output/, e.g. "A.html"; "" checks every file in output/.
    audience: "customer" for anything the customer will read, "internal" for 3C-internal notes.
    Checks that every bundle:concept-id citation exists, that a customer document cites only
    sources allowed for customers, and that no passage is copied word-for-word from a source
    the audience or you may not use, and that no template placeholder is left.
    decomposition: optional path in output/ (e.g. "01-decomposition.json"); then every requirement ID
    in it must be answered in the document, next to a citation.
    Returns ok plus errors with type, line, excerpt and ref.
    Fix every error (replace the citation, rewrite the passage) and run it again until ok is true.
    """
    from server.pi_core import output_check

    return output_check.check_workspace_output(_persona(), file, audience, decomposition)


@mcp.tool()
def check_decomposition(file: str = "01-decomposition.json", request: str = "") -> dict:
    """Check your decomposition of the customer's request before you go on.

    file: the decomposition JSON in output/. request: the request file in input/ ("" = the only one;
    for a free-text situation leave input/ empty, then only the format is checked).
    The expected requirements, lots, targets, response parts and criteria are read from the request
    itself. Fix every error (missing ID, wrong target value, wrong weight) and run it again.
    """
    from server.pi_core import output_check

    return output_check.check_workspace_decomposition(_persona(), file, request)


def main() -> None:
    if policy.get_persona(_persona()) is None:
        sys.exit("Set PI_WORKSPACE to a registered persona before starting MCP.")
    mcp.run()


if __name__ == "__main__":
    main()
