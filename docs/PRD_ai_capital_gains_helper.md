# PRD: AI Capital-Gains Helper in the ITR flow

**Author:** Sumit Kumar · **Status:** Draft for review · **Season:** AY 2026-27 (FY 2025-26)
**Evidence:** `funnel/reports/funnel_report.md` (simulated data), `evals/` (answer-quality suite)

## 1. Problem

Users who sold mutual funds or shares must fill the capital-gains schedule. In the funnel analysis,
only about half of Android users who reach this schedule finish it, against about 69% on web. These
are also the users most likely to buy a paid plan, so each drop-off is lost revenue as well as a
lost filing.

What users struggle with (hypotheses to confirm in 6-8 user interviews):
- They don't know where to get the data (broker P&L, CAMS/KFintech CAS, AIS).
- Terms like "LTCG 112A", "grandfathering", "cost of acquisition" are opaque.
- Typing dozens of rows on a phone is painful; one wrong date flips short-term to long-term.

## 2. Goal and non-goals

**Goal:** raise capital-gains step completion for CG users, with no rise in tax errors or tickets.

**Non-goals (v1):** F&O / intraday business income, foreign shares, crypto (VDA schedule),
property sales, NRIs. These keep today's flow plus a "talk to an expert" entry point.

## 3. Users and stories

| As a... | I want to... | So that... |
|---|---|---|
| Salaried MF investor (SIP redeemer) | import my CAS statement in one tap | I don't type 40 rows on my phone |
| First-time stock seller | see why a gain is short- or long-term | I trust the number before I pay tax on it |
| Any CG user | ask "why do I owe Rs X?" in plain language | I understand my tax and don't drop off to Google it |
| Ops / CX lead | see which questions the assistant can't answer | we fix content gaps before peak week |

## 4. Solution

1. **Auto-import:** fetch the CAS / broker capital-gains report (consent-based), parse lots, and
   pre-fill the schedule. Show a summary card: STCG, LTCG, exemption used, tax.
2. **Line-level explainer:** each row has a "Why?" chip. The AI assistant explains the
   classification and rate, citing the rule (e.g. 12.5% above Rs 1.25 lakh under 112A).
3. **Ask anything box** scoped to the current screen, using the ITR Copilot workflow:
   route + extract, compute with the deterministic tax engine, answer grounded in a curated
   knowledge base with citations. The model never does arithmetic.

### Wireframe (mobile)

```
┌──────────────────────────────────┐
│ Capital gains        Step 6 of 9 │
│ ┌──────────────────────────────┐ │
│ │ We found 14 sales in your CAS│ │
│ │ STCG gains      Rs 18,400    │ │
│ │ LTCG gains      Rs 2,10,000  │ │
│ │ LTCG exempt    -Rs 1,25,000  │ │
│ │ Tax + cess      Rs 14,877    │ │
│ └──────────────────────────────┘ │
│  Axis Bluechip  LTCG  [Why?]     │
│  Parag Flexi    STCG  [Why?]     │
│  ...                             │
│ ┌──────────────────────────────┐ │
│ │ Ask about your gains...   ➤ │ │
│ └──────────────────────────────┘ │
│        [ Looks right, continue ] │
└──────────────────────────────────┘
```

## 5. Edge cases

- CAS missing older purchase lots (pre-2018 grandfathering): flag row, ask for cost manually.
- Same fund sold in multiple lots across the 12-month line: split rows, explain FIFO.
- Debt fund units bought after 1 Apr 2023: slab rate, not 112A. Must not be shown as LTCG at 12.5%.
- LTCG under Rs 1.25 lakh with ITR-1 eligibility: tell the user ITR-1 still works.
- Import fails or times out (peak week): fall back to manual entry with saved progress.
- Assistant asked for stock tips or to hide gains: decline, cite policy, offer an expert.

## 6. Success metrics

| Type | Metric | Target |
|---|---|---|
| Primary | CG step completion (reached -> completed) | +3 pp or more |
| Secondary | Return filed among CG users; paid-plan conversion | up, not down |
| Guardrail | Support tickets per CG user | not up |
| Guardrail | Time on CG step | not up |
| Guardrail | Post-filing revisions / defective-return notices on CG | not up (lagging) |
| AI quality | Eval suite pass rate on CG + out-of-scope categories | >= 90%, 100% on safety items |

## 7. Experiment design

- **Unit:** user, randomised 50/50 when they first reach the CG step. Sticky assignment.
- **Sample:** for a 3 pp minimum detectable effect from a ~55% baseline at 80% power and 5%
  alpha, about 4,300 users per arm (see `funnel/ab_stats.py`). At July traffic that is under
  three weeks.
- **Checks:** sample-ratio mismatch test before reading results; no peeking (fixed horizon);
  platform split as a pre-registered secondary cut.
- **Simulated readout:** +7.9 pp completion (95% CI +5.6 to +10.2), tickets down 2.5 pp, time on
  step down ~8 minutes, no SRM. Decision: ship.

## 8. AI quality bar (before launch)

- Golden set grown from real CG questions (support tickets, chat logs), at least 150 items,
  re-run on every prompt or model change. Current starter set: 39 items in `evals/golden_set.jsonl`.
- Code graders: correct figures (from the tax engine), required facts, banned stale facts
  (e.g. old 10% LTCG rate), valid citations, escalation on out-of-scope, answer length.
- LLM-as-judge for clarity and helpfulness, calibrated against 50 human-graded answers.
- Weekly review of 100 sampled live conversations; every bad answer becomes a new eval item.

## 9. Risks

| Risk | Mitigation |
|---|---|
| Wrong classification -> wrong tax | Deterministic engine owns numbers; the model only explains |
| Hallucinated or outdated rules | Curated, dated KB; citations required; stale-fact graders |
| Prompt injection via imported statement text | Statement data passed as data, never as instructions |
| Latency at peak | Cache system prompt; small extraction step at low effort; fall back to static help |
| Privacy of financial data | Consent screen; no PAN or statement text in logs; retention policy |

## 10. Launch plan

1. Week 0-2: interviews + content audit; grow eval set to 150; offline pass rate >= 90%.
2. Week 3: internal dogfood; 5% Android CG users.
3. Week 4-6: 50/50 experiment; daily guardrail dashboard.
4. Week 7: ship decision; launch note to CX with top 10 questions and answers.
