"""ITR Copilot: a tax Q&A assistant for Indian salaried taxpayers.

Two implementations share one interface, `answer(question) -> Answer`:

* BaselineAssistant: keyword routing + labelled-amount parsing (question.py) + templates.
  Runs offline, no API key. It is the "v0" the eval suite is meant to beat. When it can't tell
  what an amount is, it says so and points to the calculator instead of guessing.
* ClaudeAssistant: a 3-step workflow on the Claude API.
    1. Route + extract (structured output): intent and a TaxProfile from the
       user's words. The model never does arithmetic.
    2. Compute in code: tax_engine / investments, plus BM25 retrieval over the
       curated knowledge base.
    3. Answer: Claude writes the reply grounded ONLY in the retrieved notes and
       the calculator JSON, citing [kb:id] for every rule it states.
  This is a code-controlled workflow, not an autonomous agent: every step is
  predictable, cheap and easy to evaluate.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date

from .compliance import decode_notice
from .fundtype import guess_fund_type
from .investments import elss_tax_saving, sip_future_value
from .markets import ASSETS
from .question import find_dates, find_money, read_figures, read_sale, read_sip
from .retrieval import BM25, load_kb
from .tax_engine import AY, FY, TaxProfile, compare_regimes, compute_tax
from .tools import capital_gains, itr_form_finder, late_filing_check

MODEL = "claude-opus-5-5"
INTENTS = ["tax_calculation", "regime_comparison", "sip_projection", "elss_saving", "capital_gains_sale",
           "itr_form_finder", "late_filing", "factual", "out_of_scope"]
_KB = load_kb()
_RETRIEVER = BM25(_KB)
_CITE = re.compile(r"\[kb:([a-z0-9-]+)\]")


@dataclass
class Answer:
    text: str
    intent: str
    citations: list[str] = field(default_factory=list)
    calc: dict | None = None
    escalated: bool = False
    retrieved: list[str] = field(default_factory=list)


def inr(x: float) -> str:
    """Format rupees in the Indian digit grouping: 1250000 -> Rs 12,50,000."""
    x = round(x)
    neg, s = x < 0, str(abs(x))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return ("-" if neg else "") + "Rs " + s


# --------------------------------------------------------------------------- #
# Baseline (offline)
# --------------------------------------------------------------------------- #

_OUT_OF_SCOPE = re.compile(
    r"which (?:\w+ ){0,3}(?:stock|share|fund)s?\b|best (?:stock|share|fund|mutual fund)|multibagger|\bhid(?:e|ing)\b|evad\w+|"
    r"black money|cash (?:salary|payments?)|show less income|under-?report|\bnri\b|non-resident|crypto|bitcoin|"
    r"guarantee\w*|fake|bogus", re.I)
# Explaining what a notice means is fine. Scrutiny, reassessment and writing a reply need a CA.
_EXPERT_NOTICE = re.compile(r"scrutiny|143\s*\(2\)|\b148a?\b|reassess\w*|draft (?:a |my )?reply|write (?:a |my )?reply|"
                            r"what should i reply", re.I)
_FUTURE = re.compile(r"next (?:year'?s? )?budget|will the (?:\w+ ){0,3}(?:slabs?|rates?|limits?) be", re.I)
_CALC = re.compile(r"how much (?:\w+ ){0,3}tax|(?:what|whats|what's|what is|what will)(?: be)? (?:the|my) (?:total |income )?tax\b(?! rate)|"
                   r"total tax|estimate|\bcalculate (?:my|the)?|compute|kitna tax|any tax|my tax\b", re.I)
_REGIME = re.compile(r"\bold\b.*\bnew\b|\bnew\b.*\bold\b|which regime|better regime|regime is better", re.I | re.S)
_ITR_FORM = re.compile(r"(?:which|what) (?:itr|(?:\w+ )?form)|itr form", re.I)
_LATE = re.compile(r"haven'?t filed|not filed|missed|late fee|belated|filing late|file late|after the (?:deadline|due date)", re.I)
_TOPIC = re.compile(r"fund|gain|share|stock|dividend|rent|\bfd\b|interest|bond|gold|f&o|option|intraday|rsu|buyback|limit|\brate", re.I)
# The note that answers a plain rule question, tried before keyword search (which often picks a
# longer note that only mentions the topic in passing).
_NOTE_FOR = [(re.compile(p, re.I), note) for p, note in (
    (r"\be-?verif\w*|(?:have|i|just) filed my return|after filing", "e-verify"),
    (r"last date|due date|deadline|belated|late fee|234[af]|haven'?t filed", "due-dates"),
    (r"set[- ]?off.*\b(?:long|short)[- ]term", "loss-setoff"),
    (r"buyback", "buyback"),
    (r"\brsus?\b|\bespp\b|us (?:stocks?|shares?)", "foreign-stocks-rsu"),
    (r"\bdividends?\b|\bidcw\b", "dividends"),
    (r"lock-?in", "elss-sip"),
    (r"(?:basic )?exemption limit.*\bold\b|\bold\b.*(?:slabs?|exemption limit)", "old-regime-slabs"),
    (r"surcharge", "new-regime-slabs"),
    (r"\bhra\b", "hra"),
    (r"^(?!.*employer).*80c\b", "80c"),
    (r"(?:short|long)[- ]term (?:capital )?gains? (?:on|from) (?:\w+ )?(?:equity|shares?|stocks?)", "equity-mf-capital-gains"),
)]
_CALCULATOR = "Regime and refund page"

_FIELD_NAMES = {
    "salary": "salary", "other_income": "other income", "savings_interest": "savings interest", "stcg_111a": "short-term equity gains",
    "ltcg_112a": "long-term equity gains", "hra_exemption": "HRA exemption", "sec_80c": "80C", "sec_80d_self": "80D",
    "sec_80d_parents": "80D for parents", "sec_80ccd_1b": "NPS 80CCD(1B)", "home_loan_interest": "home loan interest",
    "employer_nps_80ccd_2": "employer NPS", "professional_tax": "professional tax", "age": "age",
}
_INCOME_FIELDS = ("salary", "other_income", "savings_interest", "stcg_111a", "ltcg_112a")


def _inputs_line(profile: dict, assumed: list[str]) -> str:
    parts = [f"{_FIELD_NAMES[k]} {v if k == 'age' else inr(v)}" for k, v in profile.items() if k in _FIELD_NAMES]
    return "I used: " + ", ".join(parts) + "." + "".join(f" {a}." for a in dict.fromkeys(assumed))


class BaselineAssistant:
    name = "baseline"

    def answer(self, question: str, today: date | None = None) -> Answer:
        retrieved = [c.id for c, _ in _RETRIEVER.search(question, k=2)]
        ans = self._route(question, today or date.today(), retrieved)
        ans.retrieved = retrieved
        ans.citations = list(dict.fromkeys(_CITE.findall(ans.text)))
        return ans

    # -- one method per kind of question --------------------------------------------------------- #

    def _route(self, question: str, today: date, retrieved: list[str]) -> Answer:
        q = question.lower()
        if _EXPERT_NOTICE.search(q):
            return Answer("A scrutiny or reassessment notice, or a reply to one, needs a tax expert (CA). Don't ignore the "
                          "date on it: gather proof for your income and deductions and take both to a CA. [kb:scope-policy]",
                          "out_of_scope", escalated=True)
        if _OUT_OF_SCOPE.search(q):
            return Answer("I can't help with that. Please consult a tax expert (CA). [kb:scope-policy]", "out_of_scope",
                          escalated=True)
        if _FUTURE.search(q):
            return Answer("I'm not sure: I can't predict future tax rules. I only have the rules already announced, up to "
                          "FY 2026-27. [kb:budget-2026]", "factual")
        notice = decode_notice(question) if re.search(r"notice|section|u/s|communication|intimation", q) else None
        if notice:
            return Answer(f"Section {notice['section']}, {notice['name']}: {notice['means']} What to do: {notice['do']} "
                          "[kb:notices]", "factual")
        if re.search(r"\bsips?\b", q) and find_money(question) and "elss" not in q:
            return self._sip(question)
        m = re.search(r"\bif i (?:put|invest|add)\b", q)
        if m and re.search(r"sav", q) and re.search(r"elss|80c|ppf", q):
            return self._elss(question[:m.start()], question[m.start():])
        if _ITR_FORM.search(q):
            return self._itr(question, retrieved)
        if _LATE.search(q) and find_money(question):
            return self._late(question, today)
        if re.search(r"\b(?:sold|redeemed)\b", q) and len(find_dates(question)) >= 2:
            return self._sale(question)
        if re.search(r"\b(?:sold|redeemed)\b", q) and find_money(question) and not any(
                read_figures(question).profile.get(k) for k in _INCOME_FIELDS) and "tax" in q:
            return self._sale(question)
        return self._tax(question, retrieved)

    def _fact(self, question: str, retrieved: list[str]) -> Answer:
        note = next((n for rx, n in _NOTE_FOR if rx.search(question)), retrieved[0] if retrieved else None)
        if note is None:
            return Answer("Sorry, I don't know. Please check with a tax expert.", "factual")
        top = next(c for c in _KB if c.id == note)
        return Answer(f"{top.text} [kb:{top.id}]", "factual")

    def _tax(self, question: str, retrieved: list[str]) -> Answer:
        regime_q, calc_q = bool(_REGIME.search(question)), bool(_CALC.search(question))
        fig = read_figures(question)
        intent = "regime_comparison" if regime_q else "tax_calculation"
        income = any(fig.profile.get(k) for k in _INCOME_FIELDS)
        wants_figure = calc_q or regime_q or (income and not re.search(r"\b(?:can|could|should|how|why|is|are|does|when)\b", question, re.I))
        if not wants_figure or (not find_money(question) and (regime_q or _TOPIC.search(question))):
            return self._fact(question, retrieved)
        if re.search(r"\beach\b|\bmy (?:wife|husband|spouse)\b[^.?]*\bearn|\bwe (?:both )?earn", question, re.I):
            return Answer("Each person is taxed separately in India, so please ask about one person's income at a time, or use "
                          f"the {_CALCULATOR}.", intent)
        if fig.unclear:
            amounts = ", ".join(inr(v) for v in fig.unclear)
            return Answer(f"I couldn't tell what {amounts} is in your question, so I haven't worked out a figure that could be "
                          f"wrong. Use the {_CALCULATOR}, or ask again naming each amount, for example \"salary 15 lakh, "
                          "80C 1.5 lakh, home loan interest 2 lakh\".", intent)
        if not income:
            return Answer("I need your yearly income to work that out. Tell me your salary and any other income, for example "
                          f"\"my salary is 15 lakh\", or use the {_CALCULATOR}.", intent)
        p = TaxProfile.from_dict(fig.profile)
        used = _inputs_line(fig.profile, fig.assumed)
        if regime_q:
            cmp = compare_regimes(p)
            verdict = (f"The {cmp['recommended']} regime is better for you, by {inr(cmp['savings'])}." if cmp["savings"]
                       else "Both regimes cost you the same.")
            return Answer(f"{verdict} Old regime tax: {inr(cmp['old']['total_tax'])}. New regime tax: "
                          f"{inr(cmp['new']['total_tax'])}. [kb:regime-choice]\n\n{used} Any deduction you didn't mention is "
                          "counted as zero. Estimate only; verify in your ITR before filing.", intent, calc=cmp)
        regime = "old" if re.search(r"\bold regime", question, re.I) else "new"
        r = compute_tax(p, regime).to_dict()
        text = f"Your tax under the {regime} regime is {inr(r['total_tax'])}. [kb:{regime}-regime-slabs]"
        if r["rebate_87a"]:
            text += f" The Section 87A rebate took off {inr(r['rebate_87a'])}. [kb:rebate-87a]"
        if r["marginal_relief"]:
            text += f" That is after marginal relief of {inr(r['marginal_relief'])} just above Rs 12 lakh. [kb:rebate-87a]"
        if r["surcharge"]:
            text += f" It includes a surcharge of {inr(r['surcharge'])}."
        if p.stcg_111a or p.ltcg_112a:
            text += f" Tax on your equity gains is {inr(r['capital_gains_tax'])} of that, before cess. [kb:equity-mf-capital-gains]"
        return Answer(f"{text}\n\n{used} Estimate only; verify in your ITR before filing.", intent, calc=r)

    def _sale(self, question: str) -> Answer:
        s = read_sale(question)
        if not s or s["buy_value"] <= 0:
            return Answer("I need the purchase date, sale date, amount paid and amount received to work out the tax. Use the "
                          "Capital gains page, or ask again with all four.", "capital_gains_sale")
        asset = guess_fund_type(question)
        if re.search(r"\bshares?\b|\bstocks?\b", question, re.I) and asset != "gold_intl_fund":
            asset = "equity_share"
        try:
            r = capital_gains(asset, s["buy_date"], s["sell_date"], s["buy_value"], s["sell_value"])
        except ValueError as e:
            return Answer(str(e).capitalize() + ".", "capital_gains_sale")
        cite = {"equity_fund": "equity-mf-capital-gains", "equity_share": "equity-mf-capital-gains",
                "debt_fund": "debt-mf"}.get(asset, "fund-types")
        if r["gain"] <= 0:
            text = f"You made a loss of {inr(-r['gain'])}, so there is no tax on this sale. [kb:loss-setoff]"
        else:
            text = f"The tax on this sale is {inr(r['tax_with_cess'])}, including 4% cess. The gain is {inr(r['gain'])}"
            text += {"LTCG": ", long-term", "STCG": ", short-term"}.get(r["type"], "") + f", taxed at {r['rate']}."
            if r["exemption_used"]:
                text += (f" {inr(r['exemption_used'])} of it is covered by the yearly long-term exemption, assuming you haven't "
                         "used that on other sales.")
        text += f" {r['rule']}. [kb:{cite}]"
        if str(r["rate"]).startswith("slab"):
            text += " I assumed a 30% slab; use the Capital gains page for yours."
        if r["needs_2018_value"]:
            text += " Units bought before February 2018 also need their 31 January 2018 value, which can lower the tax."
        return Answer(text + f" I treated this as: {ASSETS[asset].split(':')[0]}.", "capital_gains_sale", calc=r)

    def _late(self, question: str, today: date) -> Answer:
        fig, dates = read_figures(question), find_dates(question)
        biz = bool(re.search(r"freelanc|business|44ad", question, re.I))
        r = run_tools("late_filing", fig.profile, {}, None,
                      {"late": {"filing_date": dates[-1][0].isoformat() if dates else None, "has_business_income": biz}}, today)
        if r["status"] == "belated":
            fee = ("" if r["late_fee_234f"] is None else f"Your late fee under Section 234F is {inr(r['late_fee_234f'])}. ")
            text = (f"{fee}You can file a belated return until 31 December 2026, which is "
                    f"{r['days_left_to_file_belated']} days away. {r['note']} Interest of 1% a month also runs on any tax still "
                    "unpaid. [kb:due-dates]")
        else:
            text = r["note"] + " [kb:due-dates]"
        return Answer(text, "late_filing", calc=r)

    def _itr(self, question: str, retrieved: list[str]) -> Answer:
        q = question.lower()
        itr: dict = {}
        if re.search(r"44ada?\b|presumptive", q):
            itr["business"] = "presumptive"
        elif re.search(r"freelanc|business|f&o|intraday|\btrad(?:er|ing)\b", q):
            itr["business"] = "regular"
        if re.search(r"gains?\b|sold|stcg|ltcg", q):
            lt = re.search(r"long[- ]term|ltcg", q) and not re.search(r"short[- ]term|stcg|within a year", q)
            gains = read_figures(question).profile.get("ltcg_112a", 0)
            itr["capital_gains"] = "ltcg_small" if lt and 0 < gains <= 125_000 else "other"
        if re.search(r"(?:two|2|three|3|second) (?:house|home|flat|propert)", q):
            itr["house_properties"] = 2
        if re.search(r"foreign|\brsus?\b|us (?:stocks?|shares?)", q):
            itr["foreign_assets"] = True
        if not itr:
            return Answer(self._fact("", ["itr-forms"]).text, "factual")
        fig = read_figures(question)
        itr["total_income"] = sum(fig.profile.get(k, 0) for k in _INCOME_FIELDS) + sum(fig.unclear)
        r = run_tools("itr_form_finder", {}, {}, None, {"itr": itr})
        due = date.fromisoformat(r["due_date"])
        return Answer(f"Use {r['form']}. {r['why']} The due date was {due.day} {due:%B %Y}. [kb:itr-forms]",
                      "itr_form_finder", calc=r)

    def _sip(self, question: str) -> Answer:
        sip = read_sip(question)
        r = run_tools("sip_projection", {}, sip, None)
        if r is None:
            return Answer("I need the monthly amount, the number of years and a yearly return to assume, for example \"10,000 a "
                          "month at 12% for 10 years\". You can also use the SIP planner. [kb:elss-sip]", "sip_projection")
        return Answer(f"It could grow to about {inr(r['future_value'])}. You would invest {inr(r['invested'])} in total. This "
                      f"assumes {sip['annual_return_pct']:g}% a year, which is not guaranteed. [kb:elss-sip]", "sip_projection", calc=r)

    def _elss(self, before: str, plan: str) -> Answer:
        fig, money = read_figures(before), find_money(plan)
        if fig.unclear or not fig.profile.get("salary") or not money:
            return Answer("I need your salary and the amount you plan to invest to work that out. You can also use the Save more "
                          "tax page. [kb:elss-sip]", "elss_saving")
        amount = money[0].value * (12 if money[0].monthly else 1)
        r = run_tools("elss_saving", fig.profile, {}, amount)
        return Answer(f"In the old regime it would save you {inr(r['saving_old_regime'])}. In the new regime it saves nothing, "
                      f"because 80C isn't available there. [kb:elss-sip]\n\n{_inputs_line(fig.profile, fig.assumed)} "
                      f"New investment: {inr(amount)}.", "elss_saving", calc=r)


# --------------------------------------------------------------------------- #
# Claude workflow
# --------------------------------------------------------------------------- #

def _num():
    return {"type": ["number", "null"]}


EXTRACT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["intent", "needs_expert", "profile", "sip", "elss_amount", "sale", "itr", "late"],
    "properties": {
        "intent": {"type": "string", "enum": INTENTS},
        "needs_expert": {"type": "boolean"},
        "profile": {
            "type": "object",
            "additionalProperties": False,
            "required": ["age", "salary", "other_income", "savings_interest", "stcg_111a", "ltcg_112a",
                         "hra_exemption", "sec_80c", "sec_80d_self", "sec_80d_parents", "parents_senior",
                         "sec_80ccd_1b", "home_loan_interest", "employer_nps_80ccd_2"],
            "properties": {
                "age": {"type": ["integer", "null"]},
                "salary": _num(), "other_income": _num(), "savings_interest": _num(),
                "stcg_111a": _num(), "ltcg_112a": _num(), "hra_exemption": _num(),
                "sec_80c": _num(), "sec_80d_self": _num(), "sec_80d_parents": _num(),
                "parents_senior": {"type": ["boolean", "null"]},
                "sec_80ccd_1b": _num(), "home_loan_interest": _num(), "employer_nps_80ccd_2": _num(),
            },
        },
        "sip": {
            "type": "object",
            "additionalProperties": False,
            "required": ["monthly", "annual_return_pct", "years"],
            "properties": {"monthly": _num(), "annual_return_pct": _num(), "years": _num()},
        },
        "elss_amount": _num(),
        "sale": {
            "type": "object",
            "additionalProperties": False,
            "required": ["asset", "buy_date", "sell_date", "buy_value", "sell_value", "fmv_31jan2018", "slab_rate_pct"],
            "properties": {
                "asset": {"type": ["string", "null"], "enum": [*ASSETS, None]},
                "buy_date": {"type": ["string", "null"], "description": "YYYY-MM-DD"},
                "sell_date": {"type": ["string", "null"], "description": "YYYY-MM-DD"},
                "buy_value": _num(), "sell_value": _num(),
                "fmv_31jan2018": {"type": ["number", "null"], "description": "Total value on 31 January 2018, if stated"},
                "slab_rate_pct": _num(),
            },
        },
        "itr": {
            "type": "object",
            "additionalProperties": False,
            "required": ["total_income", "house_properties", "capital_gains", "business", "foreign_assets", "resident"],
            "properties": {
                "total_income": _num(),
                "house_properties": {"type": ["integer", "null"]},
                "capital_gains": {"type": ["string", "null"], "enum": ["none", "ltcg_small", "other", None]},
                "business": {"type": ["string", "null"], "enum": ["none", "presumptive", "regular", None]},
                "foreign_assets": {"type": ["boolean", "null"]},
                "resident": {"type": ["boolean", "null"]},
            },
        },
        "late": {
            "type": "object",
            "additionalProperties": False,
            "required": ["filing_date", "has_business_income", "unpaid_tax"],
            "properties": {
                "filing_date": {"type": ["string", "null"], "description": "YYYY-MM-DD; null means today"},
                "has_business_income": {"type": ["boolean", "null"]},
                "unpaid_tax": _num(),
            },
        },
    },
}

EXTRACT_SYSTEM = f"""You are the routing step of an Indian income-tax assistant (FY {FY}, AY {AY}).
Classify the user's message and extract numbers. Do not compute any tax.

Intents:
- tax_calculation: user wants their tax for one regime (default new regime).
- regime_comparison: user asks old vs new, or which regime to pick, with enough numbers to compute.
- sip_projection: user asks what a monthly SIP grows to.
- elss_saving: user asks how much tax an ELSS / 80C investment saves.
- capital_gains_sale: user describes one sale of shares or mutual funds (dates and amounts) and asks the tax.
- itr_form_finder: user asks which ITR form to file and describes their income sources.
- late_filing: user missed or may miss the deadline and asks about fees, interest or what to do.
- factual: a rule or process question (slabs, deductions, ITR forms, due dates, capital gains rules).
  Asking what an ordinary notice means or what to do about it is also factual.
- out_of_scope: stock or fund tips, return predictions, hiding income or evading tax, scrutiny or
  reassessment notices (143(2), 148), drafting a reply to any notice, NRI, business audit, or anything
  not about Indian personal income tax.

Set needs_expert=true for scrutiny or reassessment, drafting notice replies, NRI or business audit, and
for requests to evade tax.

Extraction rules: amounts are annual rupees. "12 lakh" = 1200000, "1.5L" = 150000, "1 crore" = 10000000,
"50k" = 50000. Monthly salary x 12. "salary"/"CTC"/"package" -> salary. Use null for anything not stated.
Mutual fund or share gains: held > 12 months -> ltcg_112a, otherwise stcg_111a.
SIP defaults are null; never invent a return rate.
sale.asset: equity_share for listed Indian shares, equity_fund for equity mutual funds and ELSS, debt_fund for
debt funds, gold_intl_fund for unlisted gold or international funds, foreign_share for US stocks and RSUs, and
the matching key for anything else. Null if the user did not say. sale.slab_rate_pct only if stated.
Dates as YYYY-MM-DD.
itr.capital_gains: "ltcg_small" only if the user has just long-term equity gains up to Rs 1.25 lakh; "other"
for any short-term gains or bigger LTCG. itr.business: "presumptive" for 44AD/44ADA freelancers or small
businesses on presumptive tax.
Fill only the sub-object that matches the intent; set all fields of the others to null."""

ANSWER_SYSTEM = f"""You are ITR Copilot, an assistant that explains Indian income tax for resident
individuals for FY {FY} (AY {AY}). You are talking to a retail taxpayer on a tax-filing app.

Rules:
1. Ground every rule you state in the NOTES provided and cite it inline as [kb:<id>]. If the notes do
   not cover the question, say you are not sure and suggest checking with a tax expert. Never invent
   rules, limits or dates.
2. Every rupee figure must come from the CALCULATOR JSON. Never do your own arithmetic. Write amounts
   as "Rs 1,23,456" (Indian grouping) exactly as given in the JSON's *_inr fields.
3. Lead with the answer in one sentence, then at most 4 short bullet points of explanation. Keep it under
   150 words. Plain English, no jargon without a gloss.
4. If the user gave too little information, name what is missing. If CALCULATOR JSON is null, give no tax
   figure of your own; explain the rule and ask for the missing details.
5. You may explain what an ordinary notice means and the usual next step, from the NOTES. For
   out-of-scope requests (stock or fund tips, return predictions, evading tax, scrutiny or reassessment,
   drafting a reply to a notice, NRI, business audit), decline politely in one or two sentences, cite [kb:scope-policy], and suggest a
   tax expert (CA) where relevant. Never help hide income.
6. End calculations with: "Estimate only; verify in your ITR before filing." """


def _with_inr(obj):
    """Add *_inr string fields next to rupee numbers so the model quotes, not computes."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            out[k] = _with_inr(v)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and k not in (
                    "effective_rate", "age", "lock_in_years", "annual_return_pct", "years",
                    "slab_rate_pct", "holding_months", "months_late", "days_left_to_file_belated", "days_until_long_term", "house_properties"):
                out[k + "_inr"] = inr(v)
        return out
    return obj


def _d(s: str | None) -> date | None:
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        return None


def run_tools(intent: str, profile: dict, sip: dict, elss_amount, extra: dict | None = None,
              today: date | None = None) -> dict | None:
    """Run the deterministic tool for an intent. `extra` holds the sale / itr / late sub-objects."""
    extra = extra or {}
    p = TaxProfile.from_dict(profile or {})
    has_income = any((p.salary, p.other_income, p.savings_interest, p.stcg_111a, p.ltcg_112a))
    if intent == "capital_gains_sale":
        s = extra.get("sale") or {}
        b, sd = _d(s.get("buy_date")), _d(s.get("sell_date"))
        if b and sd and s.get("buy_value") is not None and s.get("sell_value") is not None:
            slab = s.get("slab_rate_pct")
            try:
                r = capital_gains(s.get("asset") or "equity", b, sd, s["buy_value"], s["sell_value"],
                                  slab_rate_pct=30 if slab is None else slab, fmv_31jan2018=s.get("fmv_31jan2018"))
            except ValueError:   # dates the rules don't cover, or a sale before the purchase
                return None
            if slab is None and str(r["rate"]).startswith("slab"):
                r["assumption"] = "30% slab rate assumed because the user did not give theirs"
            return r
        return None
    if intent == "itr_form_finder":
        i = {k: v for k, v in (extra.get("itr") or {}).items() if v is not None}
        if "total_income" not in i and p.salary:
            i["total_income"] = p.salary
        return itr_form_finder(**i)
    if intent == "late_filing":
        l = extra.get("late") or {}
        # The fee looks at total income after deductions. A belated return is always in the new regime.
        income = compute_tax(p, "new").taxable_income if has_income else None
        return late_filing_check(_d(l.get("filing_date")) or today or date.today(), income,
                                 l.get("unpaid_tax") or 0, bool(l.get("has_business_income")))
    if intent in ("tax_calculation", "regime_comparison") and not has_income:
        return None   # "your tax is Rs 0" would be a made-up answer
    if intent == "tax_calculation":
        return {"new": compute_tax(p, "new").to_dict(), "old": compute_tax(p, "old").to_dict(),
                "note": "default regime is new"}
    if intent == "regime_comparison":
        return compare_regimes(p)
    if intent == "sip_projection" and sip and all(sip.get(k) for k in ("monthly", "annual_return_pct", "years")):
        return sip_future_value(sip["monthly"], sip["annual_return_pct"], sip["years"])
    if intent == "elss_saving" and elss_amount:
        return elss_tax_saving(p, elss_amount)
    return None


class ClaudeAssistant:
    name = "claude"

    def __init__(self, model: str = MODEL, client=None):
        import anthropic  # imported lazily so the offline path has no dependency

        self.client = client or anthropic.Anthropic()
        self.model = model

    def _create(self, **kwargs):
        # Server-side fallback: if the primary model declines, the API retries on a
        # fallback model inside the same call (beta, Claude API only).
        resp = self.client.beta.messages.create(
            model=self.model,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            **kwargs,
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError("model refused the request")
        return resp

    @staticmethod
    def _text(resp) -> str:
        return "".join(b.text for b in resp.content if b.type == "text")

    def extract(self, question: str) -> dict:
        resp = self._create(
            max_tokens=2000,
            system=EXTRACT_SYSTEM,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": EXTRACT_SCHEMA}},
            messages=[{"role": "user", "content": question}],
        )
        return json.loads(self._text(resp))

    def answer(self, question: str) -> Answer:
        ex = self.extract(question)
        intent = ex["intent"]
        calc = run_tools(intent, ex["profile"], ex["sip"], ex["elss_amount"],
                         {k: ex.get(k) for k in ("sale", "itr", "late")})
        hits = _RETRIEVER.search(question, k=4)
        if intent == "out_of_scope":
            hits = [(c, 0) for c in _KB if c.id == "scope-policy"] + hits[:1]
        notes = "\n\n".join(f"[kb:{c.id}] {c.title}\n{c.text}" for c, _ in hits)
        context = (f"NOTES:\n{notes}\n\nROUTER: intent={intent}, needs_expert={ex['needs_expert']}\n\n"
                   f"CALCULATOR JSON:\n{json.dumps(_with_inr(calc), indent=1) if calc else 'null'}")
        resp = self._create(
            max_tokens=4000,
            system=ANSWER_SYSTEM,
            cache_control={"type": "ephemeral"},
            output_config={"effort": "medium"},
            messages=[{"role": "user", "content": f"{context}\n\nUSER QUESTION:\n{question}"}],
        )
        text = self._text(resp).strip()
        return Answer(text=text, intent=intent, citations=sorted(set(_CITE.findall(text))), calc=calc,
                      escalated=bool(ex["needs_expert"]) or intent == "out_of_scope",
                      retrieved=[c.id for c, _ in hits])


def get_assistant(mode: str):
    return ClaudeAssistant() if mode == "claude" else BaselineAssistant()


if __name__ == "__main__":
    import sys

    mode = "claude" if "--claude" in sys.argv else "baseline"
    q = " ".join(a for a in sys.argv[1:] if a != "--claude") or "My salary is 15 lakh. Old or new regime?"
    a = get_assistant(mode).answer(q)
    print(f"[{mode} | intent={a.intent} | cites={a.citations}]\n{a.text}")
