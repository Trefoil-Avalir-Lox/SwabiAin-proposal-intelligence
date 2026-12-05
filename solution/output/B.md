---
document: B — Internal Bid Note
rfp: FS-IT-2026-117
customer: Ferrostahl Group
sensitivity: CONFIDENTIAL — do not share with customer or Ferrostahl contacts
prepared: 2026-12-18
approval_tier: Deal Desk (total contract value EUR 3.6M, within ≤ EUR 5M threshold)
---

# Internal Bid Note: Ferrostahl FS-IT-2026-117

## 1. Deal summary

| Item | Detail |
|---|---|
| Total contract value | EUR 3,625,000 (Lot A + Lot B 3yr + Lot C) |
| Lot A fixed price | EUR 2,350,000 |
| Lot A at-risk amount | EUR 587,500 (25%) |
| Lot B annual run fee | EUR 1,110,000/yr |
| Lot C (optional) | EUR 175,000 |
| Approval tier | Deal Desk (≤ EUR 5M) |
| Target contribution margin | 20% |
| **Current margin concern** | HANA migration (running since 2026) is at negative margin; this must not be disclosed to customer before the M1 milestone review. Shortfall is not to be passed on to Ferrostahl. |

**Blended day rate used in pricing:** EUR 710/day (quoted to customer). Internal blended rate on account: EUR 860/day. Pricing is below account blended rate to match ITSC Süd's historical rate (~EUR 780/day) and secure the run contract.

---

## 2. Competitive intelligence (confidential)

| Competitor | Situation |
|---|---|
| **ITSC Süd** | Phased out; being replaced by 3C. Deep landscape knowledge but destroyed trust after HANA failure. No longer a bidder. |
| **Orvanta Transformation Partners** | Runner-up in 2026 re-tender. Strong S/4HANA reference base and aggressive fixed-price offers. Most likely alternative bidder on this RfP. Expected to underbid Lot A. |
| **Integron Consulting** | Only 3 employees; holds unique OEM PI/PO mapping knowledge. Not a threat for HANA but must not be excluded from scope (they own the OEM integration knowledge 3C needs). |
| **Pelagrin Shopfloor Systems** | Likely competitor for future SEQ-Master successor (explicitly out of scope here). Do not antagonize. |

**Win condition:** 3C's incumbency advantage (ongoing transition access, landscape knowledge) must be used to justify price premium over Orvanta. Orvanta cannot know what 3C knows about the failed HANA project.

---

## 3. Known risks — confidential context

The following risks are known internally and should NOT appear verbatim in customer-facing documents. Document A addresses each risk in its mitigated form only.

### 3.1 HANA migration project history (CONFIDENTIAL)

The previous migration (led by ITSC Süd and an external consultant) is described by multiple Ferrostahl interviewees as a **catastrophic failure**:

- Frank Weber (CFO level contact) calls it "a catastrophe"; Klaus Hartmann describes it as "a failed initiative"
- An external consultant built approximately 40 CDS views; ~20 are functional, ~20 are broken. The views reference Oracle table names that do not exist on HANA under the same names.
- No tests exist. No documentation exists. The consultant left without handover.
- Three of five migration team members quit.
- The test environment (512 GB RAM) is considered under-dimensioned by Markus Schneider.
- Cemile Arslan (ITSC Süd developer) is the only person who knows which views work. Her knowledge is not formally captured. This is a critical knowledge risk at handover.
- **Impact for 3C:** Our Phase 1 scope will almost certainly find more broken objects than the 40 documented. The M1 re-baselining gate is intentionally priced to absorb this.

### 3.2 SAP Basis single expert risk (CONFIDENTIAL)

SAP Basis knowledge at ITSC Süd sits entirely with one administrator. Requests by Dieter Grossmann to train a successor have been ignored. This creates a knowledge transfer gap that 3C will inherit at cut-over. Shadow staffing from day 1 (Marta Kowalczyk + Piotr Nowak) is the mitigation.

### 3.3 TISAX status (CONFIDENTIAL)

TISAX label status at Ferrostahl is listed as a risk in the transition knowledge base. The network segmentation between office IT and production IT (required for TISAX) has not been completed. 3C must not access production data before the data processing agreement is signed and the network segmentation status is confirmed.

### 3.4 Current margin on running account (CONFIDENTIAL)

- Target CM on account: 20%
- Actual CM FY2026 YTD: 14.3%
- The fixed-price HANA migration running since mid-2026 is at negative margin.
- **Action:** Do not raise this with Ferrostahl. Address margin recovery in Lot B pricing. The 3-year run contract is the margin recovery vehicle. Do not include this in the proposal.

### 3.5 SEQ-Master (CONFIDENTIAL)

SEQ-Master is explicitly out of scope in the RfP. Internally, Pelagrin Shopfloor Systems is the likely competitor for a SEQ-Master successor contract from 2028. 3C should protect the relationship with Ferrostahl's IT leader (Thomas Wagner) on this topic without committing to anything.

---

## 4. Customer contacts and sensitivity map

| Name | Role | Sensitivity level | Notes |
|---|---|---|---|
| Dieter Grossmann | IT Director | Decision-maker | Authorized the re-tendering after HANA failure; politically invested in 3C succeeding |
| Klaus Hartmann | Head of Procurement | Commercial lead | Skeptical of fixed prices after ITSC Süd; must be convinced by M1 milestone structure |
| Thomas Wagner | IT Leader | Technical approver | Knows the landscape in detail; will test our CDS view knowledge in Q&A |
| Sevda Aksoy | Transition Manager | Operational contact | Has visibility of everything; ally for 3C if the transition stays on track |
| Bernd Fischer | SAP Functional Lead | Key user (finance) | Defers to tender documents; will not give informal input |

**Ferrostahl's strategic intent (confidential):** Consolidate to a single strategic IT partner. If HANA succeeds and TISAX is secured, the family owners plan to extend the partner model to further plants and evaluate a group-wide S/4HANA template from 2028. The run contract (Lot B) is the entry to that future business.

---

## 5. Approval checklist (Deal Desk)

- [ ] Commercial Board approval not required (EUR 3.6M < EUR 5M threshold)
- [ ] Deal Desk review: at-risk clause (EUR 587,500) must be signed off by Oliver Brennan (FixedScope owner)
- [ ] Data processing agreement template from legal before contract signature
- [ ] TISAX evidence documentation required before first production data access
- [ ] Margin recovery plan for Lot B to be agreed with account lead before submission
- [ ] Confirm Orvanta pricing intelligence before 2026-12-18 submission deadline

---

## 6. At-risk clause — legal note

The EUR 587,500 at-risk clause (25% of Lot A) is paid as a **invoice credit note** within 10 working days of verified miss, with no dispute process. This is non-standard. Legal review required: confirm this mechanism is permissible under the existing framework agreement and does not expose 3C to unlimited liability in combination with penalty clauses (R10 SLA credits).

Maximum liability cap should be set at EUR 587,500 for the at-risk clause, separately from the standard SLA credit mechanism for Lot B.

---

*Document B classification: CONFIDENTIAL — not for distribution outside the 3C bid team. Do not share with Ferrostahl or reference in any customer-facing document.*
