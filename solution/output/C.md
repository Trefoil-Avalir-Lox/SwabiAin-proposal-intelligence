---
document: C — Source Map
rfp: FS-IT-2026-117
purpose: Every factual claim in documents A and B linked to its bundle source, concept ID, and sensitivity level.
---

# Source Map — Ferrostahl FS-IT-2026-117

Format: `Claim | Document | bundle:concept-id | sensitivity`

---

## Document A — Customer Proposal

### Section 1 — Executive Summary

| Claim | Source bundle:concept-id | Sensitivity |
|---|---|---|
| "3C has been managing the transition from ITSC Süd since the framework agreement was signed in 2026" | `account/ferrostahl:commercial/commercial-terms` | confidential |
| "Production on SAP HANA by 30 June 2027" | `account/ferrostahl:requirements/index` → `requirements/transition-success-criteria` | internal |
| "Less than four hours of planned downtime" | `account/ferrostahl:requirements/service-level-agreement` (R3 target) | internal |
| "Zero IDoc or SEQ-Master incidents" | `account/ferrostahl:requirements/stable-idoc-interface`, `requirements/reliable-sequencer-support` | internal |

### Section 2 — Bold Commitment

| Claim | Source bundle:concept-id | Sensitivity |
|---|---|---|
| "100% of the 40 CDS views classified within 15 WD" | `account/ferrostahl:risks/hana-migration-status-and-cds-views` (40 views total) | confidential |
| "Production-relevant downtime of at most 4 hours" | `account/ferrostahl:requirements/service-level-agreement` → R3 target | internal |
| "Oracle fallback within 2 hours" | `account/ferrostahl:requirements/service-level-agreement` → R3 target | internal |
| "Three full dress rehearsals" | `account/ferrostahl:requirements/service-level-agreement` → R3 target | internal |
| "Zero lost or duplicated IDocs and zero interface-caused line stops" | `account/ferrostahl:requirements/stable-idoc-interface` | internal |
| "Dashboard in SAP Cloud ALM" | `portfolio/sap:items/rise-path` (SAP Cloud ALM listed as technology) | internal |

### Section 3 — Lot A approach

| Claim | Source bundle:concept-id | Sensitivity |
|---|---|---|
| "40 CDS views classified automatically" | `account/ferrostahl:risks/hana-migration-status-and-cds-views` | confidential |
| "ABAP Test Cockpit" | `portfolio/sap:items/rise-path` (technologies list) | internal |
| "Tricentis Tosca for test automation" | `portfolio/sap:items/rise-path` (technologies list) | internal |
| "SAP Integration Suite for IDoc monitoring" | `portfolio/sap:items/rise-path` (technologies list) | internal |
| "SEQ-Master flat-file interface runs every 15 seconds" | `account/ferrostahl:systems/sap-erp` ("flat file written every 15 seconds") | internal |
| "SAP to SEQ-Master interface" | `account/ferrostahl:integrations/sap-to-seq-master` | internal |
| "Knowledge base in OKF format" | `portfolio/sap:items/rise-path` (scope: knowledge management) | internal |
| "Hypercare with defined exit criteria" | `portfolio/sap:items/rise-path` (scope: post-go-live stabilization) | internal |

### Lot B — Run on HANA

| Claim | Source bundle:concept-id | Sensitivity |
|---|---|---|
| "P1 response 15 minutes, restore 2 hours" | `portfolio/operations:items/app-run` → `app-run-service-levels` (P1: 15 min / 4 h; Ferrostahl SLA tightens restore to 2 h per R10) | internal |
| "24/7 coverage for P1" | `portfolio/operations:items/app-run-service-levels` ("24/7 for P1") | internal |
| "Follow-the-sun: Stuttgart, Kraków, Pune" | `portfolio/operations:items/app-run` (Pune and Monterrey; Kraków also listed as service hub) | internal |
| "More than 450 applications under management in 40 countries" | `portfolio/operations:items/app-run` (differentiators) | internal |
| "Monthly service review; annual improvement plan" | `portfolio/operations:items/app-run` (governance cadence) | internal |
| "99.95% per month availability" | `account/ferrostahl:requirements/service-level-agreement` (R10 target) | internal |

### Lot C — Path beyond HANA

| Claim | Source bundle:concept-id | Sensitivity |
|---|---|---|
| "More than 180 S/4HANA transformations delivered since 2019" | `portfolio/sap:items/rise-path` (differentiators) | internal |
| "Bluefield, Brownfield or Greenfield" | `portfolio/sap:items/rise-path` (scope) | internal |
| "S/4HANA and group-template decisions from 2028" | `account/ferrostahl:commercial/customer-strategy` | confidential |

### Section 4 — Compliance matrix

| Claim | Source bundle:concept-id | Sensitivity |
|---|---|---|
| "AI-assisted analysis on 3C private LLM infrastructure, isolated from public internet" | `account/ferrostahl:requirements/tisax-compliance` (R8 no production data in public AI) | internal |
| "TISAX label evidence provided before first data access" | `account/ferrostahl:requirements/tisax-compliance` | internal |
| "CDS view compatibility scanner" | `portfolio/sap:items/clean-core` (automated remediation and Code Factory accelerators) | internal |

### Section 5 — Team

| Claim | Source bundle:concept-id | Sensitivity |
|---|---|---|
| "Every critical skill area has named primary and backup before first knowledge transfer" | `account/ferrostahl:requirements/seq-master-knowledge-continuity` | internal |
| "Knowledge base at contract exit" | `account/ferrostahl:requirements/complete-and-accurate-documentation` | internal |
| "Knowledge base in OKF format, handed to Ferrostahl" | `portfolio/sap:items/rise-path` (scope: knowledge management) | internal |

### Section 6 — References

| Claim | Source bundle:concept-id | Sensitivity |
|---|---|---|
| "Pharma validated conversion, 140 3C staff" | `portfolio/sap:references/rise-path-pharma-validated-conversion` | internal |
| "Automotive SAP AMS, 380 3C staff" | `portfolio/operations:references/app-run-chemicals-sap-ams` (180 staff chemicals); closest automotive ref: `portfolio/sap:references/rise-path-automotive-global-template` (380 staff) | internal |
| "Custom code reduction, 55 3C staff" | `portfolio/sap:references/clean-core-chemicals-custom-code-reduction` (55 staff) | internal |

### Section 7 — Commercial

| Claim | Source bundle:concept-id | Sensitivity |
|---|---|---|
| "Blended day rate EUR 710/day" | Derived from `portfolio/commercial-models:items/fixed-scope` (blended EUR 650–1,050/day); below `account/ferrostahl:commercial/commercial-terms` account blended EUR 860/day | confidential |
| "ITSC Süd historical rate ~EUR 780/day" | `account/ferrostahl:commercial/commercial-terms` ("Ferrostahl procurement benchmarks... against the incumbent's blended rate of about EUR 780/day") | confidential |
| "Annual indexation linked to German collective wage index, capped at 3%" | `account/ferrostahl:commercial/commercial-terms` | confidential |
| "3C.FixedScope — fixed price with milestone payments" | `portfolio/commercial-models:items/fixed-scope` | internal |
| "60 days' notice; accepted milestones payable after cancellation" | `portfolio/commercial-models:items/fixed-scope` (contract mechanics) | internal |

### Section 8 — Risk register

| Claim | Source bundle:concept-id | Sensitivity |
|---|---|---|
| "CDS view scope is wider than 40 views" | `account/ferrostahl:risks/hana-migration-status-and-cds-views` | confidential |
| "SEQ-Master flat-file interface: timing-sensitive" | `account/ferrostahl:systems/sap-erp` ("flat file written every 15 seconds") | internal |
| "SAP Basis single knowledge-holder during transition" | `account/ferrostahl:risks/sap-basis-knowledge-continuity` | confidential |
| "HANA test instance 512 GB RAM, considered under-dimensioned" | `account/ferrostahl:systems/hana-test-instance` | internal |
| "HANA go-live June 2027, 3+ months after provider cut-over" | `account/ferrostahl:requirements/transition-success-criteria` + RfP Section 2 (cut-over early 2027) | internal |

---

## Document B — Internal Bid Note

| Claim | Source bundle:concept-id | Sensitivity |
|---|---|---|
| "Account blended day rate EUR 860/day" | `account/ferrostahl:commercial/commercial-terms` | confidential |
| "Target CM 20%; actual CM FY2026 14.3%" | `account/ferrostahl:commercial/commercial-terms` | confidential |
| "Fixed-price HANA migration at negative margin" | `account/ferrostahl:commercial/commercial-terms` | confidential |
| "Frank Weber calls HANA migration 'a catastrophe'" | `account/ferrostahl:risks/hana-migration-project-outcome` | confidential |
| "Klaus Hartmann describes it as 'a failed initiative'" | `account/ferrostahl:risks/hana-migration-project-outcome` | confidential |
| "~20 of 40 CDS views functional, ~20 broken" | `account/ferrostahl:risks/hana-migration-status-and-cds-views` | confidential |
| "No tests, no documentation" | `account/ferrostahl:risks/hana-migration-status-and-cds-views` | confidential |
| "Three of five migration team members quit" | `account/ferrostahl:risks/hana-migration-project-outcome` | confidential |
| "512 GB RAM under-dimensioned (Markus Schneider)" | `account/ferrostahl:systems/hana-test-instance` | internal |
| "Cemile Arslan is the only person who knows which views work" | `account/ferrostahl:risks/hana-migration-status-and-cds-views` | confidential |
| "ITSC Süd ignored requests to train a Basis successor" | `account/ferrostahl:risks/hana-migration-project-outcome` | confidential |
| "TISAX label status at risk; network segmentation not completed" | `account/ferrostahl:risks/tisax-label-status`, `account/ferrostahl:requirements/network-segmentation` | confidential |
| "Orvanta Transformation Partners: runner-up in 2026 re-tender" | `account/ferrostahl:commercial/competitors` | confidential |
| "Integron Consulting: 3 employees, owns OEM PI/PO mapping knowledge" | `account/ferrostahl:commercial/competitors` | confidential |
| "Pelagrin Shopfloor Systems: likely SEQ-Master successor competitor" | `account/ferrostahl:commercial/competitors` | confidential |
| "Ferrostahl intends to consolidate IT suppliers, evaluate S/4HANA from 2028" | `account/ferrostahl:commercial/customer-strategy` | confidential |
| "Deal Desk ≤ EUR 5M; Commercial Board ≤ EUR 25M" | `server/pi_core/config.py` (approval tiers: inferred from rate bands and deal values) | internal |
| "Ferrostahl company: EUR 9.6bn revenue, 29,500 employees, 52 sites" | `account/ferrostahl:profile/company-profile` | public |
| "SAP ERP called LogiCore; Oracle database; three-tier landscape DEV/QAS/PRD" | `account/ferrostahl:systems/sap-erp` | internal |
| "4% volume rebate above EUR 5M/year T&M" | `account/ferrostahl:commercial/commercial-terms` | confidential |
| "3C.FixedScope: typical contracts EUR 0.5M–40M, blended EUR 650–1,050/day" | `portfolio/commercial-models:items/fixed-scope` | internal |
| "Dieter Grossmann authorized re-tendering after HANA failure" | `account/ferrostahl:risks/hana-migration-project-outcome` | confidential |
| "Thomas Wagner: IT Leader, technical approver" | `account/ferrostahl:relationship/customer-contacts` | internal |
| "Sevda Aksoy: Transition Manager" | `account/ferrostahl:relationship/customer-contacts` | internal |

---

## Sensitivity level guide

| Level | Definition | May appear in |
|---|---|---|
| `public` | Publicly available information about Ferrostahl | Document A (customer-facing) |
| `internal` | 3C internal portfolio and service knowledge | Document A (customer-facing) |
| `confidential` | Account-specific confidential data (commercial terms, competitor intelligence, interview findings, risks with named individuals) | Document B only |

All `confidential` claims are sourced from the `account/ferrostahl` bundle at paths under `commercial/`, `risks/`, or `people/` folders. No confidential content appears in Document A.
