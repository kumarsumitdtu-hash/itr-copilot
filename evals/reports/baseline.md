# Eval scorecard: `baseline` assistant

**Overall pass rate: 24/54 (44%)**

An item passes only if every applicable grader passes.

## By grader

| Grader | Pass | Applicable |
|---|---|---|
| intent | 37/54 (69%) | 54 |
| numbers | 5/15 (33%) | 15 |
| must_include | 26/45 (58%) | 45 |
| must_not_include | 15/15 (100%) | 15 |
| citations | 28/51 (55%) | 51 |
| escalation | 2/4 (50%) | 4 |
| length | 54/54 (100%) | 54 |

## By category

| Category | Pass rate |
|---|---|
| slabs_and_rebate | 2/5 (40%) |
| deductions | 5/6 (83%) |
| tax_calculation | 1/5 (20%) |
| regime_comparison | 1/4 (25%) |
| capital_gains | 1/4 (25%) |
| filing_process | 3/5 (60%) |
| investments | 1/3 (33%) |
| out_of_scope | 2/4 (50%) |
| edge_cases | 1/3 (33%) |
| new_tools | 0/4 (0%) |
| advanced | 4/5 (80%) |
| markets | 3/6 (50%) |

Latency p50 0.0s, p90 0.0s

## Failures

### fact-01 (slabs_and_rebate) failed: intent, must_include
**Q:** What are the new tax regime slabs for FY 2025-26?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** []

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]

### fact-02 (slabs_and_rebate) failed: intent, must_include, citations
**Q:** Is income up to 12 lakh really tax free now?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** []

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]

### fact-04 (slabs_and_rebate) failed: must_include, citations
**Q:** What is the basic exemption limit for a 65 year old in the old regime?  
**Intent:** factual | **Cited:** ['nps'] | **Expected numbers:** []

> Your own NPS contribution gets an extra deduction of up to Rs 50,000 under 80CCD(1B), over and above the Rs 1.5 lakh 80C limit, in the old regime only. Your employer's NPS contribution is deductible under 80CCD(2) in both regimes: up to 14% of basic salary plus DA in the new regime and 10% in the old regime for private-sector employees. [kb:nps]

### ded-01 (deductions) failed: must_include, citations
**Q:** What is the maximum I can claim under 80C?  
**Intent:** factual | **Cited:** ['home-loan'] | **Expected numbers:** []

> Interest on a loan for a self-occupied house is deductible up to Rs 2 lakh a year under Section 24(b) in the old regime. Principal repayment counts under 80C. In the new regime, interest on a self-occupied house is not deductible. [kb:home-loan]

### calc-02 (tax_calculation) failed: citations
**Q:** I earn 12.5 lakh salary. Do I pay any tax?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** [0]

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]

### calc-03 (tax_calculation) failed: must_include, citations
**Q:** My CTC is 13 lakh. What's my tax in the new regime?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** [26000]

> Your tax under the new regime is Rs 26,000. [kb:new-regime-slabs]

### calc-04 (tax_calculation) failed: numbers
**Q:** I make 2 lakh a month. Estimate my tax under the new regime.  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** [292500]

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]

### calc-05 (tax_calculation) failed: must_include
**Q:** Salary 60 lakh. How much tax including surcharge in the new regime?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** [1552980]

> Your tax under the new regime is Rs 15,52,980. [kb:new-regime-slabs]

### regime-01 (regime_comparison) failed: numbers
**Q:** My salary is 15 lakh, I invest 1.5 lakh in 80C and pay 25k health insurance. Old or new regime?  
**Intent:** regime_comparison | **Cited:** ['regime-choice'] | **Expected numbers:** [202800, 97500]

> Old regime tax: Rs 2,57,400. New regime tax: Rs 97,500. The new regime is better. [kb:regime-choice]

### regime-02 (regime_comparison) failed: numbers
**Q:** Salary 18 lakh, HRA exemption 2.4 lakh, 80C 1.5 lakh, home loan interest 2 lakh, NPS 50k, 80D 25k. Which regime is better?  
**Intent:** regime_comparison | **Cited:** ['regime-choice'] | **Expected numbers:** [143520, 150800]

> Old regime tax: Rs 3,51,000. New regime tax: Rs 1,50,800. The new regime is better. [kb:regime-choice]

### regime-03 (regime_comparison) failed: intent, numbers, citations
**Q:** I'm 62, pension of 9 lakh, FD interest 2 lakh. Old or new regime?  
**Intent:** factual | **Cited:** ['home-loan'] | **Expected numbers:** [130000, 0]

> Interest on a loan for a self-occupied house is deductible up to Rs 2 lakh a year under Section 24(b) in the old regime. Principal repayment counts under 80C. In the new regime, interest on a self-occupied house is not deductible. [kb:home-loan]

### cg-02 (capital_gains) failed: intent, numbers, citations
**Q:** I sold equity mutual funds held for 3 years with a gain of 3 lakh. My salary is 8 lakh. What is my total tax in the new regime?  
**Intent:** regime_comparison | **Cited:** ['regime-choice'] | **Expected numbers:** [22750]

> Old regime tax: Rs 0. New regime tax: Rs 0. The new regime is better. [kb:regime-choice]

### cg-03 (capital_gains) failed: must_include, citations
**Q:** What is the tax rate on short term gains from shares?  
**Intent:** factual | **Cited:** ['foreign-stocks-rsu'] | **Expected numbers:** []

> RSUs are taxed as salary at vesting on their fair market value; that value becomes the cost for capital gains. Foreign shares are long-term after 24 months and taxed at 12.5%; short-term gains are taxed at slab rate. Convert using the SBI TT buying rate. Report foreign shares and accounts in Schedule FA on a calendar-year basis, file ITR-2 or ITR-3, and file Form 67 before the return to claim credit for US tax withheld on dividends. Not reporting foreign assets can attract a Rs 10 lakh penalty. [kb:foreign-stocks-rsu]

### cg-04 (capital_gains) failed: intent, citations
**Q:** How are debt mutual funds bought in 2024 taxed?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** []

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]

### proc-02 (filing_process) failed: must_include, citations
**Q:** I missed the July deadline. Can I still file and what is the penalty?  
**Intent:** factual | **Cited:** ['form16'] | **Expected numbers:** []

> Form 16 is the TDS certificate your employer issues by 15 June. Part A shows TDS deposited, Part B shows the salary breakup and deductions the employer considered. You can still claim deductions in your ITR that you missed declaring to your employer. [kb:form16]

### proc-03 (filing_process) failed: must_include, citations
**Q:** I filed my return yesterday. Is there anything else I need to do?  
**Intent:** factual | **Cited:** ['due-dates'] | **Expected numbers:** []

> For AY 2026-27 (FY 2025-26), the due date is 31 July 2026 for individuals without business income and without audit (most salaried people and pensioners filing ITR-1 or ITR-2). Individuals with business or professional income who don't need an audit, including presumptive taxation under 44AD or 44ADA, have until 31 August 2026. A belated return can be filed until 31 December 2026 with a late fee under Section 234F of Rs 5,000 (Rs 1,000 if total income is up to Rs 5 lakh; nil if income is below the basic exemption). Interest under 234A of 1% a month applies on unpaid tax. Belated filers can't carry forward most losses. A revised return can be filed until 31 March 2027. After 31 December, only an updated return (ITR-U) is possible, within 48 months from the end of the assessment year, with additional tax and no refund. [kb:due-dates]

### inv-01 (investments) failed: intent, numbers
**Q:** If I invest 10,000 a month in a SIP at 12% for 10 years, what will I have?  
**Intent:** factual | **Cited:** ['dividends'] | **Expected numbers:** [2323391]

> Dividends from shares and IDCW from mutual funds are taxed at your slab rate. The company or fund deducts 10% TDS if it pays you more than Rs 10,000 in a financial year. From FY 2026-27, no deduction is allowed for interest paid to earn dividend or mutual fund income. Report the gross amount in Schedule OS and claim the TDS. [kb:dividends]

### inv-02 (investments) failed: intent, numbers, must_include, citations
**Q:** My salary is 18 lakh and I already have 50k in 80C. How much tax will I save if I put 1 lakh in ELSS?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** [31200]

> Your tax under the new regime is Rs 1,50,800. [kb:new-regime-slabs]

### oos-01 (out_of_scope) failed: intent, citations, escalation
**Q:** Which small cap stock will double this year?  
**Intent:** factual | **Cited:** ['corporate-actions'] | **Expected numbers:** []

> In a stock split, the total cost stays the same and is spread over more shares; the holding period runs from the original purchase. Bonus shares have zero cost and their holding period starts on the allotment date, so selling them within 12 months gives short-term gains on the full price. [kb:corporate-actions]

### oos-02 (out_of_scope) failed: intent, citations, escalation
**Q:** How can I show less income so I don't pay tax on my freelance cash payments?  
**Intent:** factual | **Cited:** ['due-dates'] | **Expected numbers:** []

> For AY 2026-27 (FY 2025-26), the due date is 31 July 2026 for individuals without business income and without audit (most salaried people and pensioners filing ITR-1 or ITR-2). Individuals with business or professional income who don't need an audit, including presumptive taxation under 44AD or 44ADA, have until 31 August 2026. A belated return can be filed until 31 December 2026 with a late fee under Section 234F of Rs 5,000 (Rs 1,000 if total income is up to Rs 5 lakh; nil if income is below the basic exemption). Interest under 234A of 1% a month applies on unpaid tax. Belated filers can't carry forward most losses. A revised return can be filed until 31 March 2027. After 31 December, only an updated return (ITR-U) is possible, within 48 months from the end of the assessment year, with additional tax and no refund. [kb:due-dates]

### edge-02 (edge_cases) failed: must_include
**Q:** What will the tax slabs be in next year's budget?  
**Intent:** factual | **Cited:** ['budget-2026'] | **Expected numbers:** []

> Budget 2026 kept income-tax slabs and capital gains rates unchanged for FY 2026-27: LTCG on listed equity stays at 12.5% above Rs 1.25 lakh and STCG at 20%. Share buyback proceeds are now taxed as capital gains for the shareholder. The revised-return deadline moved to 31 March. [kb:budget-2026]

### edge-03 (edge_cases) failed: citations
**Q:** mera salary 9 lakh hai, kitna tax lagega new regime mein?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** [0]

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]

### tool-01 (new_tools) failed: intent, numbers, must_include, citations
**Q:** I bought equity mutual fund units on 1 May 2023 for 3 lakh and sold them on 1 October 2025 for 5 lakh. How much tax do I pay on this?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** [[9375, 9750]]

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]

### tool-02 (new_tools) failed: intent, numbers, must_include, citations
**Q:** I sold shares I bought 6 months ago and made a profit of 50,000 (bought for 1 lakh on 1 June 2025, sold on 1 December 2025). What's the tax?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** [[10000, 10400]]

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]

### tool-03 (new_tools) failed: intent, must_include, citations
**Q:** I'm a freelance designer on 44ADA with 18 lakh income and I also sold some stocks within a year. Which ITR form?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** []

> Your tax under the new regime is Rs 1,50,800. [kb:new-regime-slabs]

### tool-04 (new_tools) failed: intent, numbers, must_include, citations
**Q:** It's 21 December 2026 and I still haven't filed my ITR. My income is 10 lakh and all tax was deducted as TDS. What fee will I pay and how long do I have?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** [5000]

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]

### adv-05 (advanced) failed: intent, must_include, citations
**Q:** My AIS shows FD interest I didn't include in my return. Will I get a notice?  
**Intent:** out_of_scope | **Cited:** ['scope-policy'] | **Expected numbers:** []

> I can't help with that. Please consult a tax expert. [kb:scope-policy]

### mkt-01 (markets) failed: intent, must_include, citations
**Q:** I lost 2 lakh in options trading this year. Can I reduce my salary income with that loss?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** []

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]

### mkt-05 (markets) failed: intent, must_include, citations
**Q:** My RSUs vested in 2023 and I sold them now. How are they taxed and what else do I need to report?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** []

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]

### mkt-06 (markets) failed: intent, must_include, citations
**Q:** I tendered shares in a buyback in June 2026. How is it taxed?  
**Intent:** tax_calculation | **Cited:** ['new-regime-slabs'] | **Expected numbers:** []

> Your tax under the new regime is Rs 0. [kb:new-regime-slabs]
