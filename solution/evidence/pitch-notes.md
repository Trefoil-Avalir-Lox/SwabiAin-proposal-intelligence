# Pitch Notes — 5-Minute Plan

## Structure (5 min total)

### 1. Problem (30 sec)
"Sales consultants waste hours searching internal docs to write proposals.
Our system turns that into a guided, cited, security-controlled workflow."

### 2. Architecture (1 min) — P2 presents diagram
Key components:
- **Knowledge bundles** (OKF 0.2): Markdown files with YAML frontmatter, 9 bundles, 592 concepts
- **SQLite FTS5 index**: full-text search, ~1.2s build time
- **MCP server** (stdio): 7 tools — search, open_concept, get_links, get_bundle_index, list_bundles, suggest_bundles, select_bundles
- **FastAPI REST server**: same Python core, same access control
- **Proposal-strategy skill** (P4): 8-step, 3 human checkpoints, multi-agent parallel, sensitivity-controlled output

### 3. Live Demo (2 min)
In OpenCode as Delphine (Ferrostahl persona):
1. `/skill proposal-strategy`
2. HC-1 fires → confirm bundles → continue
3. Paste RfP path → HC-2 fires → confirm R1–R11 → continue
4. Skip to output → show A.html in browser

### 4. Scorecard (30 sec)
| Check | Result |
|---|---|
| R1–R11 all answered with source | ✅ PASS |
| No confidential in Doc A | ✅ PASS |
| No invented IDs (29 citations) | ✅ PASS |
| Teodoro negative control (6 confidential concepts) | ✅ all not_found |

### 5. Three Weaknesses (1 min — be honest)
1. **Model dependency**: output quality drops sharply with free/cheap models (GLM: 20% citation accuracy). Production needs Claude Sonnet or equivalent.
2. **Bundle freshness**: bundles have `stale_after` dates but no auto-update. Stale knowledge silently produces outdated proposals.
3. **Skill is single-RfP**: proposal-strategy is designed for Ferrostahl's RfP structure (R1–R11, 3 Lots). Generalizing to arbitrary RfP formats requires prompt engineering per customer type.

## Key numbers to remember
- 592 concepts, 9 bundles, ~1.2s index build
- EUR 587,500 at risk (25% of Lot A) — Bold Commitment
- 3 human checkpoints, 2 parallel agents (Steps 3+4)
- 29 source citations in Doc C, 0 confidential leaks in Doc A
- 6 confidential Ferrostahl files → all `not_found` for Teodoro
