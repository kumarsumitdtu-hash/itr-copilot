# How to walk an interviewer through ITR Copilot

## The 60-second pitch

"I built ITR Copilot, a mini version of a tax-filing product team's work. It has four parts. A
deterministic tax engine for FY 2025-26 that compares the old and new regimes. An AI tax assistant
on the Claude API, where the model routes the question and writes the answer but never does the
maths. An evaluation suite with 54 golden questions and seven graders that measures answer quality.
And a funnel analysis on a simulated filing season, in SQL, that found the capital-gains step as
the biggest leak for investors, which led to a PRD and an A/B test readout for an AI capital-gains
helper."

## How each part maps to the JD

| JD line | Where it shows |
|---|---|
| Map the funnel, find drop-offs, size the opportunity | `funnel/queries.sql`, `funnel/reports/funnel_report.md` |
| Basic SQL, pivots | SQL with CTEs and window functions; `user_summary.csv` for Sheets pivots |
| Write PRDs with user stories, edge cases, metrics | `docs/PRD_ai_capital_gains_helper.md` |
| Set up A/B tests, define success | `funnel/ab_stats.py`: z-test, CI, SRM check, MDE, sample size |
| Review AI conversations, build test sets, measure answer quality | `evals/` golden set, graders, scorecards |
| Built a project with LLM APIs and can explain it | `itr_copilot/assistant.py` |
| Personal finance | ELSS, SIP maths, direct vs regular plans, MF portfolio tax with FIFO, grandfathering and harvesting |
| Stocks, trading and fund knowledge | `markets.py`: fund-type rules, F&O and intraday trader tax with audit tests, 2026 STT trade costs, buybacks, bonus/split, RSUs, dividend TDS |
| Product sense on what confuses filers | AIS mismatch checker and notice decoder: the top sources of post-filing anxiety |

## Design decisions you should be able to defend

1. **Why the LLM doesn't do arithmetic.** Tax numbers must be exact and auditable. The model
   extracts a profile into a strict JSON schema; Python computes; the model quotes pre-formatted
   figures. A wrong number is then a code bug you can unit-test, not a model mood.
2. **Why a workflow, not an agent.** The steps are known in advance (route, compute, answer). A
   fixed pipeline is cheaper, faster, and much easier to evaluate than a model deciding its own
   tool calls.
3. **Why a curated knowledge base with citations.** Tax rules change every Budget. A small, dated
   KB is easy to update and review, and citations let a grader check grounding automatically.
   The grader also fails any answer that cites a source that doesn't exist.
4. **Why expected numbers are computed at grading time.** The golden set stores the taxpayer
   profile, not the rupee answer. If the engine changes (new Budget), the expected values update
   with it, and the golden set never goes stale.
5. **Why a baseline.** The offline rules bot scores 46% on 48 questions. You can't say an AI feature is good
   without something to compare against. Its failures (it reads "FY 2025-26" as Rs 2,025 of
   salary; it answers rule questions with the wrong chunk) are exactly the failure categories the
   graders were built to catch.
6. **Why these A/B guardrails.** An AI helper can raise completion by making people click through
   without understanding. Tickets and time-on-step catch that; post-filing revisions catch it
   later.

7. **Why FIFO matters for harvesting.** You can't pick which mutual fund units you sell, so a
   short-term lot sitting in front blocks harvesting the long-term ones behind it. The planner
   walks lots oldest-first and stops there, and it books losses before gains because set-off
   happens before the Rs 1.25 lakh exemption.

## Limitations to say out loud (interviewers like this)

- Funnel data is simulated, with planted patterns. It shows the method, not real metrics.
- Tax engine scope: resident individuals; trader tax covers F&O and intraday only (no 44AD presumptive income), surcharge marginal relief,
  or set-off of unused basic exemption against capital gains.
- 54 eval items is a starter set; a real one needs hundreds of items drawn from real user questions,
  and the LLM judge needs calibrating against human grades.
- Keyword graders can be gamed (an answer can contain "not" and still be wrong); that's why the LLM
  judge and human review exist.
- Rules are for FY 2025-26 under the Income-tax Act 1961. From 1 April 2026 the Income-tax Act 2025
  applies, with new section numbers.

## Likely questions

- *How would you know the assistant got worse after a prompt change?* Re-run the eval suite; compare
  pass rate by category and grader; block the change if safety items drop below 100%.
- *What would you measure in production?* Thumbs up/down rate, escalation rate, % answers with
  citations, conversations that end in a support ticket, and filing completion for users who used
  the assistant vs similar users who didn't.
- *What's the cost per answer?* Two API calls: a short extraction at low effort and an answer at
  medium effort, with the system prompt cached. Measure tokens from `response.usage` on the eval run.
- *What did the data tell you that you didn't expect?* Use your own run's report. For example,
  13.8% of filed returns were never e-verified: a cheap win that needs no AI.

## Talking point: why trader tax is a product problem

Lots of first-time ClearTax users are salaried people with a small F&O loss. Three things go wrong:
they file ITR-2 instead of ITR-3, they compute turnover as contract value instead of the sum of
absolute P&L, and they file late, so the loss can't be carried forward. The trader tab answers all
three on one screen. A good follow-up metric: share of F&O filers who carry a loss forward.
