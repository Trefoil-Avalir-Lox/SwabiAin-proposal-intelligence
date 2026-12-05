# T5 · Internal Bid Note — FS-IT-2026-117
**Classification: CONFIDENTIAL — Internal 3C use only. Must not be shared with Ferrostahl or any third party.**

Prepared by: Proposal Intelligence agent (Delphine persona)  
Date: 2026-12-05  
RfP: FS-IT-2026-117, Ferrostahl Group, Lots A/B/C

---

## 1. What We Know That the Customer Did Not Put in the RfP

The following facts come from 3C's internal account bundle for Ferrostahl (sensitivity: **confidential**).
They must inform our pricing, risk provisions and negotiation stance — but must not appear in Document A.

### 1.1 The HANA Migration Failure Is Worse Than the RfP Implies

The RfP states: *"A first attempt to move [LogiCore] to SAP HANA did not deliver the intended result.
The documentation we have describes the intended state of that work, not a verified one."*

The actual state, from 3C transition interviews (2026-07-15/16):

| Item | Status |
|------|--------|
| CDS views planned and delivered | 40 |
| Functional (approximate) | ~20 |
| Non-functional | ~20 — table name mismatches: Oracle source names ≠ HANA target names |
| Tests | None |
| Documentation | None |
| Handover | Never completed — project was abandoned on instruction of Dieter Grossmann |

The external consultant engaged by ITSC Süd to lead the migration was described by multiple interviewees
as "unqualified", "incompetent" and responsible for a "total failure" (sources: Klaus Hartmann, Frank Weber,
Dieter Grossmann). The test environment is described as misconfigured.

**Pricing implication:** Our baseline estimate (Phase 1) must assume that classification will find
approximately 20 views requiring rebuild, not repair. The re-baselining gate is essential — do not close
it at ±10%; keep the ±15% corridor stated in Document A. If classification reveals more than 25 broken views,
we will need a second internal approval before confirming the fixed price.

**What must not appear in Document A:** The language about "incompetent consultant", the specific
~20/~20 split (we can only state the full 40 since that is in the public RfP), and any characterization
of ITSC Süd's internal failures.

### 1.2 The HANA Test Instance Is Underdimensioned

The existing HANA test instance has **512 GB of RAM** (source: Markus Schneider interview). It has never
been systematically tested (Sabine Lehmann interview). Both interviewees described it as under-dimensioned
for continued use as a migration test environment.

**Pricing implication:** Infrastructure provisioning cost for a properly-sized test instance must be
absorbed into Lot A fixed price, as committed in Document A. Infrastructure engineering team needs to
estimate this before final sign-off. Approximate: EUR 40,000–80,000 depending on sizing requirement.

**What must not appear in Document A:** The specific 512 GB figure (this is an internal Ferrostahl system
detail from confidential interviews). Document A correctly references "HANA test environment" without
specifics.

### 1.3 Single Point of Knowledge for CDS Views

Only **Cemile Arslan** (developer at ITSC Süd) knows precisely which CDS views work and which are broken.
This knowledge is not formally captured anywhere. Sevda Aksoy and others expect significant problems at
handover. Cemile Arslan was not formally confirmed to participate in transition interviews and her
cooperation during the HANA project is uncertain.

**Risk implication:** This is the "High" knowledge concentration risk in Document A. The mitigation
(Code Factory classification can derive state from artefacts independent of incumbent cooperation) is real —
but a scenario where Cemile Arslan withholds cooperation could add 5–10 working days to Phase 1.
This is within the re-baselining corridor.

**Action needed:** Confirm with Sevda Aksoy (Transition Manager) whether Cemile Arslan has been
designated as a knowledge transfer resource for the HANA migration handover. This directly affects
our Phase 1 timeline confidence.

### 1.4 3C's Existing Offer Was Based on Incorrect Documentation

The account bundle records explicitly: *"3C prepared its offer on the basis of the existing documentation,
which does not reflect the actual state of the CDS views."*

This means the original transition contract scope for HANA does not account for the broken state.
The FS-IT-2026-117 RfP is a separate procurement specifically to address this — which is correct.
However, there may be client expectations that 3C should have already flagged the state of the views
during the existing contract. We should be prepared for this question from Klaus Hartmann in negotiations.

**Recommended response if raised:** "During the transition period we have been building a verified
picture of the actual system state. The baseline delivery in Milestone 1 is the first formal output
of that work and is priced accordingly."

### 1.5 Organizational Context Behind the Re-tendering

The failed HANA migration was the **primary trigger** for Ferrostahl dismissing ITSC Süd and re-tendering
all IT services to 3C (source: IT Services Tender decision record, 2026-07-15). Dieter Grossmann (IT
leader or director) instructed that the project be abandoned. Thomas Wagner (now IT Leader and RfP issuer)
is the person who has to live with the consequences.

**Commercial implication:** This is not a standard competitive bid. Ferrostahl is in a difficult position:
they cannot change provider again mid-migration. 3C has negotiating leverage, but using it aggressively
would be a mistake given that the relationship needs to survive a 3+ year Lot B contract. The Bold
Commitment and at-risk structure are the right way to demonstrate alignment without over-reaching on price.

---

## 2. SLA Gap Analysis — R10

| Metric | R10 Requirement | Standard 3C.AppRun | Lot B Commitment |
|--------|-----------------|-------------------|-----------------|
| P1 response | 15 min | 15 min | 15 min ✓ |
| P1 restore | 2 hours | **4 hours** ← GAP | **2 hours (enhanced)** |
| Monthly availability | 99.95% | **99.9%** ← GAP | **99.95% (enhanced)** |

The enhanced Lot B SLAs require:
1. Dedicated HANA standby instance in the same data center (automated failover within ~30 min)
2. Additional monitoring agents (Dynatrace or Datadog) with automated restart runbooks via 3C.AutonomousOps
3. 24/7 SAP Basis on-call rota — Kraków hub primary, Pune as secondary

Estimated additional cost vs. standard 3C.AppRun: EUR 12,000–18,000/month.
Lot B pricing (EUR 92,000/month) includes this uplift.

**Approval required:** Deal Desk must sign off on the enhanced SLA commitment before final proposal
submission. Freya Lindholm (ShieldOps) and Ayesha Siddiqui (AutonomousOps) need to confirm the
technical feasibility of the failover design for HANA specifically.

---

## 3. Approvals Required Before Final Submission

The following items require sign-off before the proposal can be submitted on 2026-12-18:

| Item | Required from | Deadline |
|------|--------------|----------|
| Lot A fixed price confirmation (EUR 1,800,000) | Deal Desk + Delivery Director | 2026-12-12 |
| At-risk EUR 450,000 structure sign-off | CFO approval (>EUR 100k at risk) | 2026-12-12 |
| Enhanced Lot B SLA feasibility confirmation | Freya Lindholm / Ayesha Siddiqui | 2026-12-10 |
| Infrastructure sizing for HANA test instance | Infrastructure Engineering | 2026-12-11 |
| Re-baselining corridor ±15% approval | Delivery Director | 2026-12-12 |
| Reference authorization (3 clients) | Reference Program Manager | 2026-12-10 |

---

## 4. Pricing Risks Not Visible in Document A

| Risk | Exposure | Comment |
|------|----------|---------|
| >25 views need full rebuild | +EUR 150,000–300,000 | Beyond re-baselining corridor; needs second approval gate if triggered |
| Cemile Arslan non-cooperation adds 10 days to Phase 1 | +EUR 40,000–60,000 | Within re-baselining corridor |
| Test environment sizing exceeds EUR 80,000 | Beyond current Lot A price provision | Infrastructure team must confirm before submission |
| Lot B: HANA failover requires co-location that conflicts with Ferrostahl's existing data center contract | Contract risk — unknown | Needs to be checked during due diligence; could force cloud-based standby at higher cost |

---

## 5. What Must NOT Appear in Document A

The following content is **confidential** (account bundle sensitivity: confidential) and must not be
referenced directly or indirectly in customer-facing materials:

- The specific number of non-functional CDS views (~20)
- The characterization of the external consultant as incompetent or the migration as a "catastrophe"
- Any reference to ITSC Süd's organizational failures or unauthorized production changes
- Cemile Arslan by name or role (CDS view knowledge holder)
- The specific RAM size of the HANA test instance (512 GB)
- The statement that ITSC Süd refused to train a successor (SAP Basis knowledge gap)
- Any details from the internal people assessments (Wolfgang Krause, Markus Schneider, Karl-Heinz Böhm, etc.)
- The commercial decisions records (IT Services Tender decision details, budget figures from internal decisions)
- Ferrostahl's internal cost figures for the failed migration
- Interview content from Aylin Demir, Fatma Koç, Melek Yılmaz or other Ferrostahl employees

The fact that *the existing migration was not completed* and that *documentation does not reflect actual state*
is already in the public RfP and can be referenced in Document A. Only the internal details above are restricted.

---

## 6. Negative Control Note — Teodoro (AluTech) Persona

A negative control test must be run before submission to verify that the AluTech persona (Teodoro)
cannot access the Ferrostahl confidential account bundle. Expected result: search queries for
"CDS views Ferrostahl" or "LogiCore HANA" from the Teodoro persona should return not_found or
only public portfolio content, never the confidential account items listed above.

This test has been planned; run it and record the evidence in `solution/evidence/T5/negative-control-teodoro.md`.

---

*End of internal bid note. This document may be shared within the 3C bid team and must not be distributed externally.*
