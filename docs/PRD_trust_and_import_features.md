# PRD: "Why this number?" and statement upload

**Author:** Sumit Kumar · **Status:** Draft for review · **Season:** AY 2026-27 (FY 2025-26)
**Evidence:** `funnel/reports/funnel_report.md` (simulated data), `evals/`, the live app in this repo
**Builds on:** `docs/PRD_ai_capital_gains_helper.md`. That PRD covers the AI helper; this one covers two
smaller features that sit around it and can ship, and be tested, on their own.

> All baselines below come from the **simulated** season (60,000 users). They show the method.
> Real baselines must replace them before any launch decision.

## 1. Features in one paragraph each

**A. "Why this number?"** A collapsed panel under a result (regime comparison, capital gains, fund-type tax).
It lists the steps that produced the number, what would change it (with amounts), and the rule with the date
it took effect. It is generated from the tax engine's result, never from the language model, so it cannot
disagree with the headline figure.

**B. Statement upload.** On the harvesting screen, a user uploads a CSV (or pastes rows) from a CAS or broker
statement. The app builds lots with FIFO, finds this financial year's sales, warns about rows it could not
read, and pre-fills the harvesting plan. A headline figure shows the estimated tax saved before 31 March.

## 2. Problems and hypotheses

| # | Problem (from the funnel) | Hypothesis | Feature |
|---|---|---|---|
| P1 | 24% of users drop at `deductions_reviewed`; support tickets cluster on "why is my tax X" | When users can see the steps and the rule, they stop asking support and trust the number enough to pay | A |
| P2 | Only 51% of Android users finish the capital-gains schedule; typing lots on a phone is the pain | If lots arrive from a statement, completion rises, and fewer mistakes enter | B |
| P3 | Harvesting is a once-a-year, year-end action that users postpone | A rupee figure and a deadline make the action concrete | B |

Hypotheses to confirm in 6-8 user interviews before building the production version.

## 3. Goals and non-goals

**Goals:** (A) fewer tax-explanation tickets with no drop in payment conversion; (B) higher capital-gains step
completion with no rise in tax errors.

**Non-goals (v1):** PDF statement parsing at scale, broker API integrations, tax advice beyond the rules
shown, languages beyond English and Hindi for the explanation text.

## 4. Experiment A: "Why this number?"

| | |
|---|---|
| Unit | User who reaches `tax_summary_viewed` |
| Split | 50/50, randomised by user id; same user always sees the same arm |
| Primary metric | Share of users who raise a support ticket before filing (baseline 1.5% in simulation) |
| Minimum effect to care about | -0.4 pp (1.5% to 1.1%) |
| Sample size | About 12,900 users per arm at 80% power and 5% significance (about 23,700 per arm for -0.3 pp) |
| Guardrails | Payment completion must not fall by more than 1 pp (baseline 96.2%; needs about 6,500 per arm to detect a 1 pp fall); time to file; panel error reports |
| Secondary | Panel open rate; share of openers who then pay; share who change regime after opening |
| Run time | Two weeks, covering a weekday and a weekend peak, no overlap with a pricing change |
| Checks before reading results | Sample-ratio mismatch (the repo's `srm_check`); novelty effect by comparing week 1 and week 2 |
| Decision rule | Ship if the primary metric falls and no guardrail is breached. If tickets fall but payment drops, do not ship: the panel is raising doubt, so review the wording |

**Segments to read, not to optimise on:** first-time filers vs returning, Hindi vs English, old-regime vs new-regime users.

**Risk:** users open the panel, see a rule they don't expect, and leave. That is information, but it would
show as lower conversion, so the guardrail is there on purpose.

## 5. Experiment B: statement upload

| | |
|---|---|
| Unit | Users who reach the capital-gains step with at least one sale |
| Split | 50/50; Android first, because it has the lowest baseline |
| Primary metric | Capital-gains step completion (baseline 51.4% on Android in simulation) |
| Minimum effect | +3 pp |
| Sample size | About 4,350 users per arm (at +2 pp: about 9,800) |
| Guardrails | Tax-error tickets per 100 filers; share of filers who later correct the capital-gains schedule (revised returns); upload failure rate |
| Secondary | Upload success rate; rows skipped per upload; time on step; return filed among CG users |
| Quality check | Sample 100 uploads a week and compare the app's gains with the broker's own P&L. Target: within 1% |

**Decision rule:** ship if completion rises by 3 pp or more with errors flat. If completion rises but errors
rise, hold: the parser is hiding mistakes, so fix it before widening.

**Funnel instrumentation needed (events):** `statement_upload_started`, `statement_parsed` (rows_read,
rows_used, warnings), `statement_applied`, `why_panel_opened` (surface), `why_panel_helpful` (yes or no).

## 6. Metrics tree

```
Filed returns (north star)
 ├─ CG step completion ........ B primary
 ├─ Payment conversion ........ A guardrail
 └─ Support load .............. A primary
      ├─ tickets about "why this tax"
      └─ tickets about wrong gains
```

## 7. Edge cases and what the product does

| Case | Behaviour |
|---|---|
| Row has no recognisable transaction type | Skipped, listed in warnings |
| Redemption of more units than bought before it | Capped at units found; warning asks for older statement pages |
| Units bought before 1 Feb 2018 | Warn, ask for the 31 Jan 2018 NAV; until given, tax uses actual cost |
| Same-day switch in and out | Buys are processed before sells that day |
| Future-dated rows | Skipped with a warning |
| Debt fund bought after 1 Apr 2023 | Slab rate, never shown as 12.5% LTCG |
| User edits the loaded lots | Allowed; the plan recalculates |

## 8. Risks

| Risk | Mitigation |
|---|---|
| A wrong parse silently gives a wrong tax | Always show a summary card for the user to confirm; list every skipped row; weekly accuracy sample |
| Explanation text goes stale when rules change | Rules come from the engine and carry effective dates; a test fails if the explanation and engine numbers differ |
| Statement contains PAN or folio numbers | The file is read in the session only and never stored; production would also strip identifiers before logging |
| Over-promising the savings figure | The banner says "about" and "an estimate on the lots above"; gain harvesting resets cost, loss harvesting restarts the holding period, and both are stated |

## 9. Rollout

1. Internal dogfood with the team's own statements (week 0).
2. 5% of Android CG users, watching upload failures and tickets (week 1).
3. 50/50 experiment (weeks 2 and 3).
4. Decision review, then 100% of Android, then iOS and web.

## 10. Open questions

- What share of real users have a CSV, and what share only have the CAS PDF? This decides whether PDF parsing is v1.
- Does the savings banner raise harvesting, or just clicks? Needs a follow-up on actual sales before 31 March.
- Is a ticket-based primary metric too slow in a short filing season? A fallback is panel helpfulness votes.
