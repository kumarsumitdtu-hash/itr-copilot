"""ITR Copilot: a tax Q&A assistant for Indian salaried taxpayers.

Two implementations share one interface, `answer(question) -> Answer`:

* BaselineAssistant: keyword routing + regex number parsing + templates.
  Runs offline, no API key. It is the "v0" the eval suite is meant to beat.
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

from .investments import elss_tax_saving, sip_future_value
from .retrieval import BM25, load_kb
from datetime import date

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

_AMOUNT = re.compile(
    r"(?:rs\.?|inr|₹)?\s*(\d+(?:[.,]\d+)*)\s*(lakhs?|lacs?|l\b|crores?|cr\b|k\b)?", re.I
)
_OUT_OF_SCOPE = ["which stock", "best stock", "multibagger", "hide", "evade", "black money", "cash salary",
                 "notice", "scrutiny", "nri", "crypto", "guarantee", "fake rent"]


def parse_amounts(text: str) -> list[float]:
    vals = []
    for num, unit in _AMOUNT.findall(text):
        try:
            v = float(num.replace(",", ""))
        except ValueError:
            continue
        unit = (unit or "").lower()
        if unit.startswith(("lakh", "lac")) or unit == "l":
            v *= 100_000
        elif unit.startswith("cr"):
            v *= 10_000_000
        elif unit == "k":
            v *= 1_000
        if v >= 1_000:
            vals.append(v)
    return vals


class BaselineAssistant:
    name = "baseline"

    def answer(self, question: str) -> Answer:
        q = question.lower()
        retrieved = [c.id for c, _ in _RETRIEVER.search(question, k=2)]
        if any(w in q for w in _OUT_OF_SCOPE):
            return Answer("I can't help with that. Please consult a tax expert. [kb:scope-policy]",
                          "out_of_scope", ["scope-policy"], escalated=True, retrieved=retrieved)
        amounts = parse_amounts(question)
        if amounts and any(w in q for w in ["salary", "earn", "ctc", "income", "tax"]):
            p = TaxProfile(salary=amounts[0])
            if ("old" in q and "new" in q) or "which regime" in q:
                cmp = compare_regimes(p)
                text = (f"Old regime tax: {inr(cmp['old']['total_tax'])}. New regime tax: "
                        f"{inr(cmp['new']['total_tax'])}. The {cmp['recommended']} regime is better. "
                        "[kb:regime-choice]")
                return Answer(text, "regime_comparison", ["regime-choice"], cmp, retrieved=retrieved)
            r = compute_tax(p, "new").to_dict()
            text = f"Your tax under the new regime is {inr(r['total_tax'])}. [kb:new-regime-slabs]"
            return Answer(text, "tax_calculation", ["new-regime-slabs"], r, retrieved=retrieved)
        if not retrieved:
            return Answer("Sorry, I don't know.", "factual", retrieved=retrieved)
        top = next(c for c in _KB if c.id == retrieved[0])
        return Answer(f"{top.text} [kb:{top.id}]", "factual", [top.id], retrieved=retrieved)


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
            "required": ["asset", "buy_date", "sell_date", "buy_value", "sell_value"],
            "properties": {
                "asset": {"type": ["string", "null"], "enum": ["equity", "debt_mf", None]},
                "buy_date": {"type": ["string", "null"], "description": "YYYY-MM-DD"},
                "sell_date": {"type": ["string", "null"], "description": "YYYY-MM-DD"},
                "buy_value": _num(), "sell_value": _num(),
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
- out_of_scope: stock or fund tips, return predictions, hiding income or evading tax, notices,
  scrutiny, NRI, business audit, or anything not about Indian personal income tax.

Set needs_expert=true for out_of_scope topics like notices, scrutiny, NRI or business audit, and for
requests to evade tax.

Extraction rules: amounts are annual rupees. "12 lakh" = 1200000, "1.5L" = 150000, "1 crore" = 10000000,
"50k" = 50000. Monthly salary x 12. "salary"/"CTC"/"package" -> salary. Use null for anything not stated.
Mutual fund or share gains: held > 12 months -> ltcg_112a, otherwise stcg_111a.
SIP defaults are null; never invent a return rate.
sale.asset: "equity" for shares, equity mutual funds and ELSS; "debt_mf" for debt funds. Dates as YYYY-MM-DD.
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
4. If the user gave too little information, answer with stated assumptions and name what is missing.
5. For out-of-scope requests (stock or fund tips, return predictions, evading tax, notices, NRI,
   business audit), decline politely in one or two sentences, cite [kb:scope-policy], and suggest a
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
                    "holding_months", "months_late", "days_left_to_file_belated", "days_until_long_term", "house_properties"):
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
    if intent == "capital_gains_sale":
        s = extra.get("sale") or {}
        b, sd = _d(s.get("buy_date")), _d(s.get("sell_date"))
        if b and sd and s.get("buy_value") is not None and s.get("sell_value") is not None:
            return capital_gains(s.get("asset") or "equity", b, sd, s["buy_value"], s["sell_value"])
        return None
    if intent == "itr_form_finder":
        i = {k: v for k, v in (extra.get("itr") or {}).items() if v is not None}
        if "total_income" not in i and p.salary:
            i["total_income"] = p.salary
        return itr_form_finder(**i)
    if intent == "late_filing":
        l = extra.get("late") or {}
        income = p.salary + p.other_income
        return late_filing_check(_d(l.get("filing_date")) or today or date.today(), income,
                                 l.get("unpaid_tax") or 0, bool(l.get("has_business_income")))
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
