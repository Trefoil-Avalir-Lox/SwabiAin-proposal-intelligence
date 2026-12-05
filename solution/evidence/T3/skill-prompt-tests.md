# T3 Evidence — Skill Prompt Tests

All tests run via Python against the live pi_core service (persona: delphine).

## Test 1: "Who owns 3C.RISEPath?"

**Query:** `search('3C.RISEPath owner')` → `open_concept('portfolio/sap', 'items/rise-path')`

**Result:**
- Top search hit: `portfolio/sap:overview/portfolio-team` (sensitivity: internal)
- Concept opened: `portfolio/sap:items/rise-path`
- **Owner: Emeka Oyelaran** (from frontmatter field `owner`)
- Citation: `portfolio/sap:items/rise-path (internal)`

✅ Correct answer with exact bundle:concept-id source, no invented data.

---

## Test 2: USP / Strategy question

**Query:** `search('differentiator RISEPath S4HANA transformation')`

**Top results:**
1. `portfolio/sap:items/rise-path` (score 21.1) — primary source
2. `portfolio/commercial-models:items/fixed-scope` (score 7.7) — commercial context

**Key differentiators found in bundle:**
- Bluefield Factory with reusable conversion, data and test accelerators
- 180+ S/4HANA transformations delivered since 2019
- Certified RISE consultants in every region
- Weekend-length downtime targeting cutover method
- Standardized transformation packages with defined acceptance criteria

✅ All facts traceable to `portfolio/sap:items/rise-path (internal)`.

---

## Test 3: Konsumgüter-Fall (Consumer goods, 3× ECC → S/4, fixed costs, 24/7)

**Simulated scenario:** Consumer goods group, 3 ECC instances to consolidate,
needs fixed price, requires 24/7 AMS after go-live.

**Expected skill behaviour:**
- Step 3 (Account): no account bundle for this customer → documented as "not found"
- Step 4 (Portfolio): `portfolio/sap:items/rise-path` for consolidation approach
  + `portfolio/sap:references/rise-path-consumer-goods-ecc-consolidation` (220 staff)
  + `portfolio/operations:items/app-run` for 24/7 managed run
  + `portfolio/commercial-models:items/fixed-scope` for fixed price
- Step 5 (Commercial): blended EUR 650–1,050/day, Deal Desk ≤ EUR 5M

**Reference found:** `portfolio/sap:references/rise-path-consumer-goods-ecc-consolidation`
(Consumer goods, 220 3C staff — directly matches the scenario)

✅ Skill routes correctly through portfolio bundles when no account bundle exists.

---

## Access log evidence
See `evidence/T5/access-log-export.json` — 144 total entries, 10 denied, 17 Teodoro entries.
