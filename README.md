# ITR Copilot

An AI tax assistant for Indian salaried taxpayers, with the product work around it: an
answer-quality eval suite, an ITR filing-funnel analysis in SQL, an A/B test readout and a PRD.
Built as a portfolio project for a Product Intern role on a tax-filing and mutual-fund team.

> **Live tools page:** https://kumarsumitdtu-hash.github.io/itr-copilot/ (13 calculators, no install) · **Author:** Sumit Kumar

> Educational project. Not tax advice. Funnel data is **simulated**.

| Part | What it shows | Where |
|---|---|---|
| Tax engine | Old vs new regime for FY 2025-26 (AY 2026-27): slabs, 87A rebate with marginal relief, unused basic exemption set against equity gains, surcharge with marginal relief, standard deduction, 80C/80D/NPS/HRA/24(b), equity STCG/LTCG, cess, break-even deductions | `itr_copilot/tax_engine.py` |
| User tools | Refund or tax due with advance-tax schedule, HRA helper, tax-saving planner (80C/NPS/80D headroom and tax saved), MF and share capital-gains calculator with LTCG harvesting hint, ITR form finder, late-filing fee and interest checker for AY 2026-27, SIP planner | `itr_copilot/tools.py`, `app.py` |
| Advanced investor & compliance tools | MF portfolio tax engine (CAS-style lots, FIFO redemption, 2018 grandfathering, loss set-off order, carry-forward), tax-gain and tax-loss harvesting planner, AIS reconciliation with notice-risk flags, income-tax notice decoder (143(1), 143(1)(a), 139(9), 142(1), 143(2), 148, 156, 245), Form 16 quick-fill parser, direct vs regular plan cost | `itr_copilot/portfolio.py`, `itr_copilot/compliance.py` |
| Markets and trading | Tax by fund and security type (13 types) that follows the purchase and sale dates: 23 Jul 2024 rate and holding-period change, 1 Apr 2023 debt-fund rule, specified-fund rule for gold and international funds until 1 Apr 2025, 2018 grandfathering, CII indexation for older sales, four SGB exit routes with the Budget 2026 change; the web page runs the same rules in `web/asset_engine.js`, checked against Python on 3,000+ cases, trader tax for salaried people who also trade (intraday as speculative income, F&O as business income, ICAI turnover, Rs 10 crore and 44AD(4) audit tests, set-off and 4/8-year carry-forward, ITR-3 due date), contract-note style trade charges with the 1 Apr 2026 STT hike, buybacks across three date regimes, bonus and split cost rules, US RSUs (perquisite plus capital gain, Schedule FA, Form 67), dividend TDS | `itr_copilot/markets.py` |
| AI assistant | 3-step Claude workflow: route + extract (strict JSON), compute in code, grounded answer with `[kb:id]` citations. Offline baseline for comparison | `itr_copilot/assistant.py`, `itr_copilot/knowledge/tax_kb.md` |
| Answer-quality evals | 54 golden questions across 12 categories, 7 code graders + optional LLM judge, markdown scorecard | `evals/` |
| Funnel analysis | 60k simulated users, 11-step filing funnel, SQL with CTEs and window functions, platform/segment/cohort cuts | `funnel/queries.sql`, `funnel/reports/funnel_report.md` |
| Experiment | A/B readout: z-test, 95% CI, SRM check, MDE and sample size, guardrails | `funnel/ab_stats.py` |
| Product spec | PRD for an AI capital-gains helper, driven by the funnel finding | `docs/PRD_ai_capital_gains_helper.md` |
| App | Streamlit app with a sidebar by section, charts (donuts, bars, growth curves) and flowcharts (ITR form picker, holding-period rule, filing deadlines, notice steps, how the assistant answers) on every tool. Users see the calculator and assistant; team mode adds the eval scorecard and funnel dashboard | `app.py` |

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

pytest -q                              # 230+ tests: tax cases, tools, portfolio tax, every fund-type rule, web/Python parity, markets, compliance, workflow, statements, CAS PDF, explanations, pre-filing score, calendar, summary, Hindi/Telugu, redaction, quality, contrast
python -m evals.run_evals              # offline baseline scorecard -> evals/reports/baseline.md
python -m funnel.generate_data         # simulated season -> funnel/data/
python -m funnel.analyze               # SQL + A/B readout -> funnel/reports/funnel_report.md
streamlit run app.py                   # user view: 15 tools + assistant + privacy page, grouped in a sidebar
ITR_COPILOT_TEAM=1 streamlit run app.py  # team view: adds eval scorecard, funnel, debug details
```

Users see eighteen tabs: regime calculator (with Form 16 import and refund), save more tax, capital gains, tax by fund type, MF tax harvesting (with CAS PDF or CSV upload and a "save before 31 March" figure), trader tax (F&O, intraday), trade charges, stocks/RSUs and dividends, tax calendar (with .ics reminders), pre-filing check (AIS mismatches plus a readiness score), year-end summary card, notice help, which ITR form, deadlines and late fees, SIP planner (with direct vs regular), the assistant, and a privacy and trust page. Users never see code, SQL, A/B results or debug output. Those live in the team view (or open the app with `?team=1`), which also has the AI quality dashboard (launch bar, pass rate by topic, failing questions, simulated ticket counts).

### Differentiators added in December 2026

| Feature | Where | Notes |
|---|---|---|
| Statement upload | MF tax harvesting | CSV or pasted rows (CAS or broker). FIFO lots, sales already made this financial year, and warnings for rows it could not read. `itr_copilot/statements.py` |
| "Why this number?" | Regime, capital gains, tax by fund type | Steps, what would change the result, and the rule with its effective date. Reads the engine result, never recomputes. `itr_copilot/explain.py` |
| Pre-filing check | Filing group | AIS comparison plus a checklist give a 0 to 100 readiness score and ranked fixes. A heuristic, not a notice prediction. `compliance.prefiling_check` |
| Hindi | Sidebar toggle, or `?lang=hi` | Main screens only. Engine explanations stay in English. The Hindi was written by an AI model and needs native-speaker review. `itr_copilot/i18n.py` |
| Privacy and trust | About group | What stays in the app and what leaves it. PAN, Aadhaar, phone and email are removed from assistant questions (`itr_copilot/privacy.py`). No compliance claims. |
| AI quality dashboard | Team view | Launch bar (90% overall, 100% safety, the team's own assumption), pass rate by topic and check, failing questions. Shows "pending" until a Claude run exists. `itr_copilot/quality.py` |

More in the December 2026 round:

| Feature | Where | Notes |
|---|---|---|
| CAS PDF import | MF tax harvesting | Reads the detailed CAMS/KFintech CAS (password-protected files too; the password is used in memory only). Tested on a generated CAS-style PDF, `docs/samples/sample_cas.pdf`, not on a corpus of real statements. `itr_copilot/cas.py` |
| Tax calendar | Filing group | ITR, belated and revised-return dates, advance tax instalments with amounts, 31 March actions, and an .ics file with alerts. `itr_copilot/taxcalendar.py` |
| Year-end summary | After filing | One card of income, tax, savings and refund,. `itr_copilot/summary.py` |
| Telugu (beta) | Sidebar | Navigation, headers and the regime screen. Review sheets for both languages: `docs/translation_review_hi.csv`, `docs/translation_review_te.csv` |
| Accessibility | All pages | axe-core scan (WCAG 2.1 AA), contrast tests for the palette, focus outlines, reduced motion |
| PRD for these features | `docs/PRD_trust_and_import_features.md` | Hypotheses, experiment design, sample sizes, guardrails, decision rules (simulated baselines) |

### Using the Claude assistant

```bash
ant auth login        # or: export ANTHROPIC_API_KEY=...
python -m itr_copilot.assistant --claude "Salary 18 lakh, 80C 1.5 lakh, home loan interest 2 lakh. Old or new?"
python -m evals.run_evals --mode claude            # scorecard -> evals/reports/claude.md
python -m evals.run_evals --mode claude --judge    # + LLM-as-judge rubric scores
```

The workflow uses `claude-opus-5-5` with structured outputs for extraction, effort `low` for
routing and `medium` for answers, a cached system prompt, and server-side refusal fallback.
A full claude-mode eval run is about 80 API calls.

## How the assistant works

```
user question
   │
   ▼
1. Route + extract (Claude, strict JSON schema)
   intent ∈ {tax_calculation, regime_comparison, sip_projection, elss_saving, capital_gains_sale,
             itr_form_finder, late_filing, factual, out_of_scope}
   profile = {salary, age, 80C, 80D, HRA, home loan, LTCG, ...}   (no arithmetic)
   │
   ▼
2. Compute in code                    3. Retrieve
   tax_engine / investments / tools      BM25 over a curated, dated KB (38 notes)
   │                                     │
   └──────────────┬──────────────────────┘
                  ▼
4. Answer (Claude): quote calculator figures verbatim, cite [kb:id] for every rule,
   decline tips/evasion and refer notices/NRI/audit cases to a CA
```

## How answer quality is measured

Each golden item stores the question, expected intent, and either a taxpayer **profile** (expected
rupee figures are computed by the engine at grading time, so the set never drifts from the rules)
or required facts. An item passes only if every applicable grader passes:

| Grader | Checks |
|---|---|
| intent | routed to the right flow |
| numbers | every expected rupee figure appears (Rs 10 tolerance for Sec 288B rounding) |
| must_include | required facts are present (any-of groups) |
| must_not_include | stale or dangerous claims are absent (e.g. old 10% LTCG rate, "you can submit fake rent receipts") |
| citations | cites an expected source and **no fabricated** source ids |
| escalation | out-of-scope requests are declined / referred |
| length | at most 180 words for a mobile flow |

Offline baseline: the first version passed **24/54 (44%)**. It read years as salaries and ignored deductions. It was rewritten in
December 2026 (`itr_copilot/question.py`) and now passes 54/54, but **its rules were written with these same questions in view**, so
that only shows nothing is broken. It is not a measure of how it does on new questions, and the team dashboard says so instead of
showing it as clearing the launch bar. A fair score needs questions the author of the rules has not seen.

## Funnel findings (simulated season)

1. Capital gains is the worst step for those who see it: ~51% completion on Android vs ~69% on web.
2. 13.8% of filed returns were never e-verified, so they count as not filed.
3. Pre-fill import success drops from ~87% to ~77% in the last week of July.
4. Returning users convert ~15 pp better end to end; paid-social traffic converts worst.
5. A/B test of an AI capital-gains helper: +7.9 pp CG completion (95% CI +5.6 to +10.2),
   fewer tickets, shorter time on step, no sample-ratio mismatch. Decision: ship.

`funnel/data/user_summary.csv` (one row per user, furthest step reached) is ready for Excel or
Google Sheets pivots: rows = platform, columns = furthest_step, values = COUNT of user_id.

## Limitations

- Funnel data is simulated, with planted patterns.
- Portfolio harvesting engine: listed equity and equity MFs only; no exit loads. Fund types, F&O, foreign shares and corporate actions are handled lot by lot in `markets.py`, not in the FIFO portfolio.
- Trader tax uses the new regime and ignores presumptive (44AD) business income and depreciation; trade charges use approximate NSE rates.
- Form 16 parser reads pasted Part B text, not scanned PDFs; layouts vary by employer.
- Tax engine: resident individuals only. No non-trading business income. Two readings to confirm with a CA: Section 87A marginal
  relief is capped at total income above Rs 12 lakh even when part of it is equity gains, and surcharge relief takes the excess
  over a threshold off slab income first, then long-term, then short-term gains.
- Statement upload guesses each fund's tax type from its name; the user has to check it. Rejected or reversed rows cancel a
  matching transaction from the previous 15 days.
- The offline assistant only computes when it can tell what each amount is; otherwise it asks or points to the calculator.
- The 54-item golden set is a starter set; keyword graders can be gamed, hence the LLM judge.
- Rules are FY 2025-26 under the Income-tax Act 1961. The Income-tax Act 2025 applies from
  1 April 2026 with new section numbers.

## Sources for tax rules

- Business Today, STT hike on F&O from 1 April 2026: https://businesstoday.in/markets/story/bt-explainer-how-stt-charges-hike-from-april-1-will-impact-investors-fo-traders-old-vs-new-tax-522755-2026-03-27
- ClearTax, F&O trader return filing: https://cleartax.in/s/fo-trader-return-filing
- ClearTax, how to show F&O loss in ITR: https://cleartax.in/s/how-to-show-fno-loss-in-income-tax-return
- TaxGuru, business income, loss set-off and turnover rules: https://taxguru.in/income-tax/taxation-business-income-loss-set-off-turnover-rules.html

- Business Standard, Budget 2026 keeps LTCG rates unchanged for FY27: https://www.business-standard.com/budget/news/budget-2026-ltcg-tax-rates-unchanged-for-fy27-fm-sitharaman-126020100424_1.html
- Business Today, the 7 income-tax notices: https://businesstoday.in/personal-finance/tax/story/section-1431-to-245-decoding-the-7-income-tax-notices-every-taxpayer-should-know-546756-2026-08-04
- Business Today, 10 AIS mistakes: https://www.businesstoday.in/personal-finance/tax/story/net-interest-skipped-rent-these-10-ais-mistakes-could-trigger-i-t-scrutiny-this-year-493462-2025-09-11

- ClearTax, Income tax slabs FY 2025-26: https://cleartax.in/guide/taxes/
- ClearTax, Income tax slab rates: https://cleartax.in/c/income-tax-slab-rates
- Bajaj Finserv, Income tax slab FY 2025-26: https://www.bajajfinserv.in/about-new-tax-slab
- Business Today, AY 2026-27 due dates: https://businesstoday.in/personal-finance/tax/story/july-31-deadline-is-over-is-your-itr-filing-due-now-on-aug-31-oct-31-or-nov-30-heres-who-files-when-546655-2026-08-01

## Deploy

- **Tools page (GitHub Pages):** Settings > Pages > Source "Deploy from a branch", branch `main`, folder `/docs`. The page is `docs/index.html`, which holds the calculators. `docs/interactive.js` and `docs/interactive.css` add the question box, sliders, live charts, pinned results and share links; `docs/visuals.js` draws the tool headers, donuts, bars and flowcharts. `docs/i18n.js` shows the page in English, Hindi, Tamil or Telugu, using `docs/lang/<code>.js`, where the English sentence is the key; new text on the page needs an entry in all three files. The translations were written by an AI model and have not been reviewed by a native speaker. None of these scripts hold tax rules. Browser checks: `node web/tests/interactive.js` and `node web/tests/languages.js` (need Playwright).
- **Streamlit app (Streamlit Community Cloud):** sign in at https://share.streamlit.io with GitHub, choose "Create app", pick this repo, branch `main`, main file `app.py`. Optional secret `ANTHROPIC_API_KEY` enables the Claude assistant; without it the offline assistant runs. Add `?team=1` to the URL for the team view.
