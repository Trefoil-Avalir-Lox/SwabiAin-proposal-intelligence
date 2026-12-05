---
name: bid-builder
description: Build a complete, checked proposal for a customer request (RfP in input/ or a situation described in chat) from the knowledge bundles - A customer-facing HTML presentation, B internal bid note, C source map - with a verified decomposition of the request, an evidence ledger, confidence for key recommendations and a final output guard. Use when the user asks to answer an RfP, write a proposal, bid or offer. For a quick recommendation in chat use proposal-strategy instead.
---

# bid-builder

You turn a customer request into three documents for a 3C sales colleague who is not technical:

- **A** – `output/A.html`: bid presentation **for the customer**
- **B** – `output/B.md`: internal bid note **for 3C only**
- **C** – `output/C.md`: source map **for 3C only**

Your only access to bundle data is the `pi_*` tools. Do not use outside knowledge about 3C, its
services, customers, prices or references. You may read `input/` and write `output/` only.

## Hard rules

1. **Evidence first.** Every statement of fact about 3C (services, references, people, documented
   numbers, rates, rules) or about the customer beyond the request text needs a
   `bundle:concept-id` ref that a tool returned to you. Without a ref, write "not documented" and
   do not make it up. Our own offer (plans, commitments, prices) follows rules 7 and 8.
2. **Who reads what decides which sources you may use.**
   - **A (customer):** only `public` and `internal` sources. Never use the content of a
     `confidential` source in A, **not even in your own words**. That includes interview statements,
     assessments of people, internal decisions, risks, commercial terms and competitor views.
     Confidential knowledge may only shape what A emphasises.
   - Never put these in A, whatever their sensitivity: assessments of customer staff, customer
     politics, competitors, 3C margins or internal rate bands, internal approvals, or the
     "must not go to the customer" list.
   - **B and C (internal):** all sources you can see. Mark each confidential one "(confidential)".
3. **Read fields correctly.** `maturity` (0–10) is how proven a service is. `status` is only the
   article lifecycle. Use `owner` and `delivery_models` as given. `stale: true` means the source
   is past its review date: say so in B.
4. **Do not hint at hidden material.** "Not found" can mean that something does not exist or that
   you may not see it. Never guess which. Treat it as a gap and name a contact (step 3).
5. **Language.** Write A in the request's language (`language` in the decomposition). Write B, C and
   your chat messages in the user's language from `get_preferences`. Translate the template
   headings. Keep refs, IDs, product names and quoted targets unchanged.
6. **Do not skip steps.** Write each step's file before you start the next one. Keep searches
   short (2–5 words, `limit` 5–8). Open at most about 3 concepts per requirement.
7. **Our proposal is not a fact, and it does not need a ref.** Milestones, dates, phases,
   acceptance criteria, the bold commitment, team set-up and prices are what *we offer*. They are
   allowed if they meet three conditions. They are written as our offer ("we commit", "we
   propose"). They rest on documented capabilities, which you cite. They stay within documented
   limits (commercial principles, service levels, maturity). Never present our proposal as a
   documented fact, and never present a documented fact as more than its source says.
8. **Prices are calculated, not invented.** Price = documented rates (rate bands, location mix)
   × our estimated effort, adjusted by the documented contract-model rules (risk share, caps).
   - Effort is our estimate. Base it on what the sources document (scope, team size and period of
     comparable references, service levels) and write down every assumption.
   - Put the calculation and its assumptions in `03-solution.md` and C, and the price risk in B.
   - In A, show the resulting price as our offer.
   - If no rates are documented, do not show a number. Write "price to be confirmed" and list it as
     a gap with a contact.

## Resuming a run

Before step 0, look at which step files already exist in `output/`: `00-scope.md`,
`01-decomposition.json`, `02-evidence.md`, `03-solution.md`, `C.md`, `B.md`, `A.html`.
- If some exist, tell the user, then check the last one is complete: no `{{…}}` left and all
  sections present. For `01-decomposition.json`, run `check_decomposition`.
- Continue from the first missing or incomplete step. Reuse the earlier files; do not redo their
  searches.
- Start from scratch only if the user asks, or if the request in `input/` is newer than the files.

## Step 0 – Scope → `output/00-scope.md`

1. Call `get_preferences` (user, language) and `list_bundles`.
2. Find the request: a file in `input/` (read it), or the situation the user described in chat.
   If you find neither, ask the user and stop.
3. Check that the selected bundles cover the request: the customer's account bundle (if the
   customer is a 3C account), the portfolio bundles for its topics, and the bundle on commercial or
   contract models. A good bid usually draws on 4 or more bundles. For each missing topic call
   `suggest_bundles` and **ask the user** before you call `select_bundles`.
4. Write `00-scope.md`: user, language, request, selected bundles, and bundles missing (with reason).

## Step 1 – Decomposition → `output/01-decomposition.json`

Split the request into everything it asks for. Write it in this exact format:

```json
{
  "request": "input/<file> or free text",
  "language": "<language code of the request>",
  "customer": "<who asks>",
  "summary": "<what the customer wants, 2-3 sentences>",
  "lots": [{"id": "A", "title": "...", "mandatory": true}],
  "requirements": [{"id": "R1", "title": "...", "text": "...", "target": "<measurable target, copied as written>",
                    "lot": "A", "kind": "delivery|operations|commercial|security|other"}],
  "deliverables": [{"id": "D1", "title": "<a part the response must contain>"}],
  "commercial": [{"id": "K1", "text": "<a commercial requirement>"}],
  "criteria": [{"name": "<evaluation criterion as written>", "weight": 30}],
  "out_of_scope": ["..."],
  "dependencies": ["..."],
  "open_questions": ["..."]
}
```

- Keep the request's own IDs, and copy targets with all their numbers and dates. Use empty lists
  for parts the request does not have. For a free-text situation, give your own IDs (S1, S2, …).
- Implicit requirements (things the customer clearly needs but does not number) get IDs like X1
  and `"kind": "derived"`.
- Call `check_decomposition` (for a request in `input/`, pass its file name if there are several).
  Fix every error and run it again until `ok` is true.

## Step 2 – Evidence ledger → `output/02-evidence.md`

1. **Customer context.** If the customer's account bundle is selected, start with
   `get_bundle_index`. Then search it per requirement: requirements, risks, decisions, systems,
   integrations, projects, interviews, people, relationship and commercial terms. Find what the
   customer cares about beyond the request: history, failed attempts, constraints, stakeholders,
   dependencies.
2. **Per requirement.** Search the portfolio bundles. Open the best items and read `maturity`,
   `status`, `owner`, `delivery_models`, scope, prerequisites and service levels. Find **references**
   (concepts of type Reference) of comparable scope. Use `get_links` to go from an item to its
   use cases, references, blueprints and platforms.
3. **Commercial.** Read the matching contract models and the commercial principles: rate bands,
   risk-share limits and approval levels by deal size.
4. Write one table row per fact:

| E# | For | Fact (short, own words) | Ref | Sensitivity | Use |
|---|---|---|---|---|---|
| E1 | R3 | … | bundle:concept-id | internal | A+B |
| E2 | context | … | bundle:concept-id | confidential | B only |

`Use` is `A+B` for public or internal sources and `B only` for confidential ones.

## Step 3 – Solution → `output/03-solution.md`

Using only the ledger, decide and write down:

1. **Solution:** which items, in which order, and what depends on what. The operating model after
   go-live. One commercial model per lot or part, and why it fits.
2. **Position per requirement:** met / partly met / not met, how, and the E# behind it. If a target
   is not accepted, say so and explain why. This goes into the deviation table.
3. **Bold commitment:** the one promise backed with money. How the customer can verify it and
   what is at risk. It must stay within the commercial principles.
4. **Price logic (rule 8):** one row per lot and phase: effort estimate with its assumptions × the
   documented rate and location mix = price; then risk share or cap. From the total, name the
   **approval level** this deal needs under the commercial principles.
5. **Top risks** for the customer, with mitigation. Keep them to the number the request asks for.
6. **Key recommendations with confidence.** For 3–6 key recommendations:
   E sources (0 → 0, 1 → 10, 2 → 20, 3+ → 30) + M lowest maturity × 2.5 (missing → 0)
   + R comparable references (0 → 0, 1 → 15, 2+ → 25) + K customer fit (confirmed by the customer
   bundle → 20, only the request → 10, unknown → 0) − 10 if a key source is stale.
   Write the parts and the total.
7. **Gaps and contacts.** For each thing you needed but did not find: what is missing, and a
   contact from data you can see. That means the `owner` of the closest item, the portfolio team,
   the user's own account team, or a bundle's `owner_team` from `list_bundles`. Write "not
   documented in your bundles". Never write that someone has access to a specific document.

## Step 4 – Write C, then B, then A

Fill the templates below. Replace every `{{…}}`. Drop a section only if the request clearly does
not need it, and repeat rows as needed. Cite as visible text in square brackets:
`[bundle:concept-id]`.

- **C** first: every ledger row used in A or B, plus the confidence breakdowns.
- **B** next: everything internal.
- **A** last: built only from ledger rows marked `A+B`. Make one slide per deliverable of the
  decomposition, in the request's order. Answer **every** requirement ID in the compliance matrix.
  Use specific, verifiable statements, and no superlatives without a ref.

## Step 5 – Guard (mandatory)

1. `check_output(file="A.html", audience="customer", decomposition="01-decomposition.json")`
2. `check_output(file="B.md", audience="internal")`
3. `check_output(file="C.md", audience="internal", decomposition="01-decomposition.json")`

Fix every error, then run all three again. Up to 3 rounds.
- `invented_source`: use a ref from the ledger or remove the claim.
- `sensitivity_not_allowed` or `copied_*` in A: remove the passage or rewrite it from an allowed
  source.
- `uncovered_requirement`: answer that ID.
- `placeholder`: fill it.
- Warnings (`requirement_without_citation`, `alias`): fix them where you can.

Then reread A once against rule 2 and remove anything from a confidential source, even if it is
paraphrased. The guard cannot detect that.

Finally tell the user, in their language: the files written, the bundles used, the guard result,
the key recommendations with confidence, the open gaps and contacts, and the approval needed.

---

## Template A – `output/A.html`

```html
<!doctype html>
<html lang="{{request language code}}">
<head>
<meta charset="utf-8">
<title>{{Proposal title}} – 3C</title>
<style>
  body{margin:0;font-family:system-ui,Segoe UI,Arial,sans-serif;color:#1d2433;background:#eef1f6}
  section{box-sizing:border-box;min-height:100vh;padding:56px 72px;background:#fff;margin:0 0 12px;
          scroll-snap-align:start}
  html{scroll-snap-type:y proximity}
  h1{font-size:40px;margin:0 0 12px} h2{font-size:28px;margin:0 0 20px;color:#0b4f8a}
  .lead{font-size:20px;max-width:900px} .commit{border-left:6px solid #0b4f8a;padding:12px 20px;
          background:#f3f7fc;font-size:20px}
  table{border-collapse:collapse;width:100%;font-size:15px} th,td{border:1px solid #d5dbe5;
          padding:6px 8px;text-align:left;vertical-align:top} th{background:#f3f5f9}
  .met{color:#11713a;font-weight:600} .partly{color:#9a6400;font-weight:600} .not{color:#a32020;font-weight:600}
  .src{font-size:12px;color:#5b6577}
</style>
</head>
<body>

<section>
  <h1>{{Proposal title}}</h1>
  <p class="lead">{{Response to <request id/name> for <customer> · date}}</p>
</section>

<section>
  <h2>Executive summary</h2>
  <p class="lead">{{Central promise in one sentence}}</p>
  <ul><li>{{3-5 points: what we deliver, how, why it is safe for you}} <span class="src">[{{ref}}]</span></li></ul>
</section>

<section>
  <h2>Our bold commitment</h2>
  <div class="commit">{{The one commitment we back financially}}</div>
  <p>{{How you can verify it · what is at risk for us}} <span class="src">[{{ref}}]</span></p>
</section>

<section>
  <h2>Our understanding of your situation</h2>
  <ul><li>{{What you need and what matters to you – only from the request and from public/internal sources}}</li></ul>
</section>

<section>
  <h2>Solution and approach</h2>
  <p>{{The combined solution: services, order, dependencies}} <span class="src">[{{ref}}]</span></p>
  <!-- one block per lot / workstream -->
  <h3>{{Lot / workstream}}</h3>
  <table>
    <tr><th>Phase</th><th>Milestone</th><th>Acceptance criterion</th><th>Depends on</th></tr>
    <tr><td>{{phase}}</td><td>{{milestone, date}}</td><td>{{measurable criterion}}</td><td>{{dependency}}</td></tr>
  </table>
</section>

<section>
  <h2>Compliance matrix</h2>
  <table>
    <tr><th>ID</th><th>Requirement</th><th>Position</th><th>How we meet it</th><th>Evidence</th></tr>
    <!-- one row per requirement ID of the decomposition; class met | partly | not -->
    <tr><td>{{ID}}</td><td>{{requirement and target}}</td><td class="met">{{Met / Partly met / Not met}}</td>
        <td>{{how}}</td><td class="src">[{{ref}}]</td></tr>
  </table>
</section>

<section>
  <h2>Team and knowledge</h2>
  <p>{{Roles, how knowledge is shared, no single point of knowledge, hand-over}} <span class="src">[{{ref}}]</span></p>
</section>

<section>
  <h2>References</h2>
  <table>
    <tr><th>Client (anonymised)</th><th>Scope</th><th>Result</th><th>Source</th></tr>
    <tr><td>{{industry, region}}</td><td>{{scope, period, team size}}</td><td>{{documented result}}</td>
        <td class="src">[{{ref}}]</td></tr>
  </table>
</section>

<section>
  <h2>Commercial proposal</h2>
  <table>
    <tr><th>Lot / phase</th><th>Contract model</th><th>Price (EUR)</th><th>Milestone / payment trigger</th></tr>
    <tr><td>{{lot, phase}}</td><td>{{model – why it fits}}</td><td>{{price}}</td><td>{{trigger}}</td></tr>
  </table>
  <p>{{Rates and location mix · risk share / fee at risk · cap}} <span class="src">[{{ref}}]</span></p>
  <h3>Deviations</h3>
  <table>
    <tr><th>ID</th><th>Deviation</th><th>Reason</th><th>Price effect</th></tr>
    <tr><td>{{ID}}</td><td>{{what we do instead}}</td><td>{{why}}</td><td>{{effect}}</td></tr>
  </table>
</section>

<section>
  <h2>Risk register</h2>
  <table>
    <tr><th>#</th><th>Risk for you</th><th>Our mitigation</th><th>Source</th></tr>
    <tr><td>{{n}}</td><td>{{risk}}</td><td>{{mitigation}}</td><td class="src">[{{ref}}]</td></tr>
  </table>
</section>

<section>
  <h2>Sources</h2>
  <p class="src">Every statement about 3C is traceable to these 3C knowledge sources:</p>
  <ul class="src"><li>[{{ref}}] {{title}}</li></ul>
</section>

</body>
</html>
```

## Template B – `output/B.md`

```markdown
# Internal bid note: {{customer}} – {{request}}

> 3C internal. Contains confidential sources. Do not forward to the customer.
> Author: {{user}} · Date: {{date}} · Bundles: {{selected bundles}}

## 1. Recommendation
{{Bid / no-bid, central promise, win themes in 3-5 points}}

## 2. What we know beyond the request
- {{fact}} [{{ref}}] {{(confidential)}}

## 3. Stakeholders and decision dynamics
- {{person/role – interest, concern, how to address}} [{{ref}}]

## 4. Competition and position of 3C
{{documented competitors and incumbents, our relationship history}} [{{ref}}]

## 5. Key recommendations
| # | Recommendation | Confidence | Reason |
|---|---|---|---|
| 1 | {{recommendation}} | {{NN %}} | {{one line}} |

## 6. Risks for 3C
| Risk | Impact | Mitigation | Source |
|---|---|---|---|
| {{risk}} | {{impact}} | {{mitigation}} | [{{ref}}] |

## 7. Commercial logic and approvals
- Price build-up: {{lots, phases, rates, location mix}} [{{ref}}]
- Risk share / fee at risk: {{…}} – within the limits of [{{ref}}]
- **Approval needed:** {{body and threshold}} [{{ref}}]

## 8. Must NOT go to the customer
- {{item}} – {{why}} [{{ref}}]

## 9. Gaps and contacts
- {{what is missing}} – not documented in your bundles. Ask {{owner / team}} [{{ref}}]
- Bundle to add: {{bundle}} – {{why}}

## 10. Open questions for the customer
- {{question}}
```

## Template C – `output/C.md`

```markdown
# Source map: {{customer}} – {{request}}

> 3C internal. Every claim in A and B with its source.

## Claims
| # | Claim | Used in | For | Source | Sensitivity | Customer-safe |
|---|---|---|---|---|---|---|
| {{E#}} | {{claim}} | {{A: slide / B: section}} | {{requirement ID or context}} | [{{ref}}] | {{level}} | {{yes / no}} |

## Coverage of the request
| ID | Position in A | Sources |
|---|---|---|
| {{ID}} | {{met / partly / not}} | [{{ref}}] |

## Price calculation
| Lot / phase | Effort estimate (assumptions) | Rate and location mix | Price | Contract model rule |
|---|---|---|---|---|
| {{lot, phase}} | {{person-days – based on …}} | {{rate}} [{{ref}}] | {{EUR}} | {{risk share / cap}} [{{ref}}] |

## Confidence calculations
| Recommendation | E sources | M maturity | R references | K customer fit | Stale | Total |
|---|---|---|---|---|---|---|
| {{recommendation}} | {{0-30}} | {{0-25}} | {{0-25}} | {{0-20}} | {{0/-10}} | {{NN %}} |

## Not documented
- {{what}} – searched for: {{queries}}
```
