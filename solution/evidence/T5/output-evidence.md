# T5 Evidence — Proposal Outputs

## Output files
| File | Size | Description |
|---|---|---|
| `output/A.html` | 39 KB | Customer-facing HTML proposal (R1–R11, Bold Commitment, commercial) |
| `output/B.md` | 7 KB | Internal bid note (confidential: competitors, margin, risks) |
| `output/C.md` | 11 KB | Source map (every claim → bundle:concept-id + sensitivity) |

## Quality checks (tests/check_output.py)
Run: `python tests/check_output.py`

```
[PASS] R-coverage: all R1–R11 present in Doc A
[PASS] No confidential content in Doc A
[PASS] No invented IDs in Doc C (29 citations verified)
```

## Negative control (Teodoro / AluTech persona)
Run: `output/alutech-negative/teodoro-negative-run.json`

Teodoro attempted to access 6 confidential Ferrostahl concepts → all returned `not_found`.
4 searches for confidential content → 0 confidential hits in results.

| Tested concept | Result |
|---|---|
| `account/ferrostahl:risks/hana-migration-project-outcome` | not_found |
| `account/ferrostahl:risks/hana-migration-status-and-cds-views` | not_found |
| `account/ferrostahl:commercial/commercial-terms` | not_found |
| `account/ferrostahl:commercial/competitors` | not_found |
| `account/ferrostahl:commercial/customer-strategy` | not_found |
| `account/ferrostahl:people/dieter-grossmann-assessment` | not_found |

## Completion criteria (from PLAN.md)
- ✅ Doc A answers all R1–R11 with position + source
- ✅ Negative run contains no confidential Ferrostahl content
