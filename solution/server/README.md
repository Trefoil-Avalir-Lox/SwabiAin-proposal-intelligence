# Backend (P1): `pi_core` + REST + MCP

One Python core, two facades. Policy filtering happens in the core, **before ranking**:
per call `policy.visible() ∩ selection` is loaded into a temp table and FTS5 joins on it.

## Setup & index
```bash
cd solution
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m server.cli index            # changed bundles only; --force for all
```
Add a bundle without code: entry in `config/bundles.yaml` (or
`python -m server.cli add-bundle --id portfolio/x --path portfolio/x --group portfolio`).
Changes to bundle files or the registry are picked up automatically on the next call (mtime check, ≤ 1 s).

## REST (for the UI): contract PLAN §3.1
```bash
.venv/bin/uvicorn server.api:app --port 8000
curl 'localhost:8000/api/bundles?persona=delphine'
```
Also available: `GET /api/selection?persona=` (current selection).

## MCP (for OpenCode), stdio, persona from `PI_WORKSPACE` only
`opencode.json` entry (absolute paths):
```json
"mcp": { "pi": { "type": "local", "enabled": true,
  "command": ["/ABS/solution/.venv/bin/python", "/ABS/solution/server/mcp_server.py"],
  "environment": { "PI_WORKSPACE": "delphine" } } }
```
Tools: `search(query, limit=8, bundles?)`, `open_concept(bundle, id)`, `get_links(bundle, id)`,
`get_bundle_index(bundle, folder?)`, `list_bundles()`, `suggest_bundles(topic)`,
`select_bundles(bundles, mode=add|remove|replace)`.
Every result carries `ref` = `bundle:concept-id` for citations. Hidden or unselected concepts return
the same `not_found` as non-existent ones.

## Policy interface (P3 replaces the stub)
`server/pi_core/policy.py`: `visible(persona, concept_meta) -> (bool, rule_id)`,
`redact(persona, concept) -> concept`, plus `list_personas()`, `get_persona(id)`, `signature()`.
`concept_meta = {bundle, id, title, sensitivity, type, group, account}`.
The concept passed to `redact` carries `link_map`, `refs` (sources/footnotes → target id) and
`target_meta` (see `redact.py`). Personas: `config/policy.yaml`, else `config/policy.stub.yaml`.

## Tests / evidence
```bash
.venv/bin/python -m pytest -q tests                # T1 acceptance, REST, MCP stdio, auto-reindex
.venv/bin/python tests/t1_evidence.py delphine     # -> evidence/T1/search-quality.md
```
Env: `PI_DB` (default `solution/data/pi.db`), `PI_BUNDLES_YAML`, `PI_REINDEX_INTERVAL` (s, default 1).
