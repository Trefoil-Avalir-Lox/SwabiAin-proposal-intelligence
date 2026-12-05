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

## REST for the UI
```bash
.venv/bin/uvicorn server.api:app --host 127.0.0.1 --port 8000
curl 'localhost:8000/api/bundles?persona=delphine'
```
Also available: `GET /api/selection?persona=` (current selection),
`GET /api/preferences?persona=` and `PUT /api/preferences` with `{persona, language}`
(UI language switch; languages in `config/preferences.yaml`, default `de`).
Bundle cards also carry `contacts: [{name, role, responsibility}]` from the bundle's team concept
(only if the persona may see it).

Workspace endpoints for the UI (persona's own workspace only, flat files in `input/` and
`output/`, no `..`, absolute paths or symlinks; errors as `{error, detail}`):

| Method | Path | Purpose |
|---|---|---|
| GET / POST | `/api/workspace` | info `{path, exists, command}` / create it (same as `cli make-workspace`) |
| POST | `/api/request` `{persona, name, content}` | upload the request into `input/`; returns `customer_bundle_id` (or warning `customer_not_recognized`), `title`, `subtitle`, `deadline`, `facts` (header table) and a `preview` parsed from the request (requirements, lots, criteria, deliverables). Errors: `unsupported_file`, `empty_file`, `path_not_allowed` |
| GET | `/api/requests`, `/api/request?file=` | list / read uploaded requests |
| GET | `/api/recommend?file=` | bundles for the request: `covered_requirements` per bundle, `recommended` (covers ≥ 2 requirements or is the customer's account), example hits |
| GET / PUT | `/api/outputs`, `/api/output?file=` / `/api/output` `{persona, file, content}` | list, read and save A/B/C and the step files |
| POST | `/api/check` `{persona, file, audience, decomposition?}` | `check_output` for the UI (same result as the MCP tool) |
| GET | `/api/run?check=true` | progress from the step files in `config/run_steps.yaml`, plus the check result per final document |
| GET | `/api/decomposition` | the agent's `01-decomposition.json` with `check_decomposition` |
| GET | `/api/account-view?bundle=` | customer view: visible concepts of an account bundle by folder (order and titles from its `index.md`) |
| GET | `/api/concept?ref=` | tooltip data for a `bundle:concept-id` (same visibility and selection as `open_concept`) |
| GET | `/api/search?q=&limit=&bundles=` | the `search` tool over REST |
`POST /api/reindex?persona=<id>` rebuilds the index and reports visible concept
counts for that persona.
The UI simulates login through the `persona` parameter. Local processes on the
demo host can reach REST. The OpenCode workspace blocks shell and web tools.

## MCP for OpenCode 2.2.7

Use the solution's Python environment to generate a workspace. Put the RfP in
that workspace's `input/` folder. Start OpenCode with the same command and
`--launch`. Set `OPENROUTER_API_KEY` in the operator's environment and choose
an OpenRouter model in the session.

```powershell
# From solution/ on Windows
.\.venv\Scripts\python.exe -m server.cli make-workspace delphine
.\.venv\Scripts\python.exe -m server.cli make-workspace delphine --launch
```
On macOS and Linux, use `.venv/bin/python`. The launcher gives each persona
its own OpenCode config and session store and starts a standalone instance.
The MCP subprocess requires a registered `PI_WORKSPACE` and uses the same
SQLite index as REST. The agent can read `input/` and write `output/` within
its workspace. The launcher installs the skills from the template:
`proposal-strategy` (recommendation, USPs, strategy in chat; T3) and `bid-builder`
(A/B/C proposal with decomposition, evidence ledger and guard; T5). Use a fresh workspace for each demo persona.

Tools: `search(query, limit=8, bundles?)`, `open_concept(bundle, id)`, `get_links(bundle, id)`,
`get_bundle_index(bundle, folder?)`, `list_bundles()`, `suggest_bundles(topic)`,
`select_bundles(bundles, mode=add|remove|replace)`, `get_preferences()` (UI language and the user's
own name/role/team), `check_decomposition(file, request)` (agent's decomposition vs. the target read
from the request in `input/`), `check_output(file, audience=customer|internal, decomposition?)`
(final check of a document in the workspace's `output/`: invented sources, sensitivity per audience,
copied text, template placeholders and, with a decomposition, every requirement ID answered;
rules in `config/output_rules.yaml`).
Every result carries `ref` = `bundle:concept-id` for citations. Hidden or unselected concepts return
the same `not_found` as non-existent ones.

## Policy interface
`server/pi_core/policy.py`: `visible(persona, concept_meta) -> (bool, rule_id)`,
`redact(persona, concept) -> concept`, plus `list_personas()`, `get_persona(id)`, `signature()`.
`concept_meta = {bundle, id, title, sensitivity, type, group, account}`.
The concept passed to `redact` carries `link_map`, `refs` (sources/footnotes → target id) and
`target_meta` (see `redact.py`). Personas and rules are loaded from `config/policy.yaml`.
Search and suggestions build their FTS5 corpus from visible, structurally
redacted content. A reference label linked to a hidden concept is removed along
with its target. The filter relies on bundle sensitivity for ordinary prose.

## Access log

`GET /api/log?persona=delphine&format=json` returns the selected persona's
activity. Use `format=csv` for the same fields as a download. The export
omits raw queries, redaction events, and restricted concept identifiers.
The backend keeps detailed decisions, queries, and redaction records in the
SQLite `access_log` table for local audit.

## Tests / evidence
```bash
.venv/bin/python -m pytest -q tests                # T1 acceptance, REST, MCP stdio, auto-reindex
.venv/bin/python tests/t1_evidence.py delphine     # -> evidence/T1/search-quality.md
.venv/bin/python tests/check_output.py output/A.html --audience customer --persona delphine     --decomposition output/01-decomposition.json                                 # exit 1 on errors
.venv/bin/python tests/check_decomposition.py output/01-decomposition.json --request input/rfp.md
```
Env: `PI_DB` (default `solution/data/pi.db`), `PI_BUNDLES_YAML`, `PI_REINDEX_INTERVAL` (s, default 1).
