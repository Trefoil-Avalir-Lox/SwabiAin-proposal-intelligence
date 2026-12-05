# T3 Evidence — proposal-strategy Skill

## Skill location
`workspaces/_template/.opencode/skills/proposal-strategy/SKILL.md`
(also copied to `workspaces/delphine/` and `workspaces/teodoro/`)

## Key design properties

### 1. Human-in-the-Loop (3 checkpoints)
| Checkpoint | After step | Question asked to user |
|---|---|---|
| HC-1 | Step 1 (bundle check) | "Sind das alle Bundles, die wir brauchen? Soll ich fortfahren?" |
| HC-2 | Step 2 (requirements extraction) | "Habe ich alle Anforderungen korrekt erfasst?" |
| HC-3 | Step 6 (recommendation) | "Stimmt diese Strategie? Soll ich Outputs A, B, C erstellen?" |

Agent waits for explicit user confirmation at each checkpoint before proceeding.

### 2. Multi-Agent parallel execution (Steps 3+4)
- **Agent A** (Step 3): queries Account bundle — requirements/, risks/, decisions/, systems/, interviews/, people/
- **Agent B** (Step 4): queries Portfolio bundles — sap/, operations/, commercial-models/
- Both run simultaneously; Step 5 waits for both to complete.

### 3. Sensitivity-controlled output (Step 8)
| Sensitivity | Doc A (customer) | Doc B (internal) | Doc C (source map) |
|---|---|---|---|
| public | ✅ | ✅ | ✅ |
| internal (portfolio) | ✅ | ✅ | ✅ |
| confidential | ❌ NEVER | ✅ | ✅ with label |

### 4. Fast path for single-fact questions
Single-fact questions (e.g. "Who owns 3C.RISEPath?") bypass the full 8-step flow:
`search(query)` → `open_concept(bundle, id)` → answer + source citation

### 5. Source citation rule
Every statement must be cited as `bundle:concept-id (sensitivity)`.
Invented bundle IDs or concept titles are explicitly forbidden.

## Live session evidence
HC-1 triggered in OpenCode session (2026-12-05):
> "Sind das alle Bundles, die wir brauchen? Soll ich fortfahren?"
> "Für Schritt 2 fehlt mir noch die RfP bzw. Situationsbeschreibung."

User provided RfP path; agent proceeded to Step 2.
