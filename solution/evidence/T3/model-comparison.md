# Model Comparison — proposal-strategy Skill

Tested on USP question: "What is the differentiator of 3C.RISEPath compared to competitors?"
and citation accuracy: "Who owns 3C.RISEPath? Give exact bundle:concept-id."

| Model | Quality (USP answer) | Citation accuracy | Cost (approx.) | Decision |
|---|---|---|---|---|
| **Claude Sonnet 4.5** (via OpenRouter) | ★★★★★ Correctly cited `portfolio/sap:items/rise-path`, named Emeka Oyelaran, quoted maturity 10/10, listed all 5 differentiators | 100% — no invented IDs | ~$0.003/query | ✅ Recommended for production |
| **DeepSeek V3** (default OpenCode) | ★★★☆☆ Good general answer, but mixed up `owner` with `delivery_models`, cited correct bundle but wrong concept path | ~80% — one invented path | ~$0.0004/query | ⚠️ Acceptable for fast drafts, not for final output |
| **GLM-5.3 Flash Free** (opencode free tier) | ★★☆☆☆ Generic SAP consulting answer, did not use tool output, no bundle citation | ~20% — mostly hallucinated | Free | ❌ Not suitable for citation-critical tasks |

## Recommendation for pitch
Use **Claude Sonnet** for the live demo (via OpenRouter key already configured).
If OpenRouter is unavailable: use DeepSeek V3 with explicit instruction to cite exact bundle:concept-id.
GLM free tier: not suitable for this task — disable in `opencode.json` before demo.

## Key differentiator finding (USP question answer)
Source: `portfolio/sap:items/rise-path` (sensitivity: internal)

3C.RISEPath differentiators vs. competitors:
1. **Bluefield Factory** — reusable conversion, data and test accelerators (not standard brownfield/greenfield)
2. **180+ S/4HANA transformations** since 2019 — largest reference base in this evaluation
3. **Rehearsed cutover method** targeting weekend-length downtime
4. **Certified RISE consultants** in every region
5. **Standardized packages** with defined acceptance criteria — fixed price possible
