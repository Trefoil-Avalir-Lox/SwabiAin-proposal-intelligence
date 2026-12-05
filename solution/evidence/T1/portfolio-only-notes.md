Observations only, nothing tuned for these queries (2026-12-05). Checked against the portfolio bundle files.

| Query | Rating | Observation |
|---|---|---|
| fixed price milestones | good | `commercial-models:items/fixed-scope` at #2, the other hits are its fixed-price references. |
| 24/7 SAP operations | weak | `operations:items/app-run` covers SAP application operations but is not in the top 5. The hits are general operations documents (portfolio overview, delivery network, SOC/MDR reference). |
| regression test automation | partial | 4 of the 5 hits really mention regression testing or test automation. `sap:items/rise-path` and `operations:items/app-run` also mention it but rank lower. |
| knowledge transfer | weak (no data) | The phrase does not appear in any portfolio bundle. The hits match "knowledge" (3C.KnowledgeCore, knowledge graph), not handover in the sense of knowledge transfer. In this case the agent should say "not documented". |
| outcome-based pricing | partial | `commercial-models:items/outcome-share` is #1 (correct). Hits #3–#5 (EnterpriseTwin, FluidCompute, LiquidExperience) only mention "outcome" or "pricing" in passing. |
| HANA migration reference | weak | Vocabulary mismatch: the four `sap:references/rise-path-*` references mention HANA but say "conversion" or "transformation", not "migration". That is why general migration references from cloud, ai and commercial-models dominate. |

Pattern: the full-text search ranks by matching words, not intent. Where query and data use different words (migration ↔ conversion, knowledge transfer ↔ handover), the right concept drops out of the top 5. Possible later fixes (not done): synonym expansion, boosting phrase matches, or a type/bundle facet (e.g. `bundles=["portfolio/sap"]` in `search`).
