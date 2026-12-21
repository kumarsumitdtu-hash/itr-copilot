"""'Why this number?': turn an engine result into a plain-English explanation.

Nothing here computes tax on its own. Every figure is read from the result the
engine already returned, or from a second call to the same engine to answer
"what if" (for example, the same sale one day later). That keeps the explanation
and the headline number from ever disagreeing.

An explanation is a dict:
    steps:        [(title, text)]   how the number was reached, in order
    rules:        [(rule, since)]   the law or rule used, and when it took effect
    what_changes: [str]             what would move the number, with amounts
"""

from __future__ import annotations

from datetime import date

from .markets import ASSETS, D_APR25, D_APR26, D_DEBT, D_JUL24, asset_gain_tax, classify
from .tax_engine import (CAP_80C, FY, LTCG_112A_EXEMPTION, REBATE_87A, STANDARD_DEDUCTION, TaxProfile,
                         compute_tax)


def _inr(x: float) -> str:
    x = round(x)
    s = str(abs(x))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return ("-" if x < 0 else "") + "Rs " + s


def _d(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


# --------------------------------------------------------------------------- #
# Capital gains by fund / asset type
# --------------------------------------------------------------------------- #

def _rule_refs(kind: str, buy: date, sell: date, sgb_mode: str, r: dict, rule: dict) -> list[tuple[str, str]]:
    refs: list[tuple[str, str]] = []
    new = sell >= D_JUL24
    asset = rule["asset"]
    if asset in ("equity_share", "equity_fund", "equity_fof", "reit_invit"):
        if new:
            refs.append(("Sections 111A and 112A: 20% short-term, 12.5% long-term above the exemption",
                         "Finance (No. 2) Act 2024, for sales on or after 23 July 2024"))
        else:
            refs.append(("Sections 111A and 112A: 15% short-term, 10% long-term above the exemption",
                         "In force for sales before 23 July 2024"))
        if rule["grandfather"]:
            refs.append(("Grandfathering of cost to the 31 January 2018 value (Section 55(2)(ac))",
                         "Units bought on or before 31 January 2018"))
    elif asset == "debt_fund" and buy >= D_DEBT:
        refs.append(("Section 50AA: taxed at slab rate whatever the holding period", "Units bought on or after 1 April 2023"))
    elif asset in ("gold_intl_fund", "listed_etf_other") and buy >= D_DEBT and sell < D_APR25:
        refs.append(("Section 50AA 'specified mutual fund' (35% or less in Indian equity)",
                     "Bought 1 April 2023 or later and sold before 1 April 2025"))
    elif asset == "sgb":
        if sgb_mode != "exchange" and sell >= D_APR26 and sgb_mode != "rbi_maturity_original":
            refs.append(("SGB exemption limited to original subscribers who hold to maturity",
                         "Budget 2026, from 1 April 2026"))
        elif sgb_mode != "exchange":
            refs.append(("SGB redemption exemption (Section 47(vii)(b))", "Exempt when redeemed with RBI at maturity"))
    if new and asset not in ("equity_share", "equity_fund", "equity_fof", "reit_invit") and rule["lt"] not in ("slab", "exempt"):
        refs.append(("Long-term rate of 12.5% without indexation", "Finance (No. 2) Act 2024, for sales on or after 23 July 2024"))
    if not new and rule.get("lt_index"):
        refs.append(("Long-term rate of 20% with indexation", "In force for sales before 23 July 2024"))
    if r.get("exempt"):
        refs.append((f"Annual long-term equity exemption of {_inr(rule['exemption'])}",
                     "Rs 1.25 lakh from FY 2024-25; Rs 1 lakh before"))
    return refs


def explain_fund_tax(kind: str, buy: date, sell: date, cost: float, sale_value: float, r: dict,
                     sgb_mode: str = "exchange", slab_rate_pct: float = 30, fmv_31jan2018: float | None = None,
                     ltcg_exemption_left: float | None = None) -> dict:
    """Explain a result from markets.asset_gain_tax, given the same inputs."""
    rule = classify(kind, buy, sell, sgb_mode)
    steps: list[tuple[str, str]] = []
    name = ASSETS.get(rule["asset"], kind).split(":")[0]
    steps.append(("What you sold", f"{name}. Bought {_d(buy)}, sold {_d(sell)}. Invested {_inr(cost)}, "
                                    f"received {_inr(sale_value)}, so the gain is {_inr(sale_value - cost)}."))

    lt_m = rule["lt_months"]
    if lt_m is None:
        steps.append(("Holding period", f"You held it {r['months_held']} months. For this kind of holding the "
                                         "period does not matter: gains are taxed the same way whenever you sell."))
    else:
        verdict = "long-term" if r["long_term"] else "short-term"
        line = (f"You held it {r['months_held']} months. It counts as long-term only if held for more than "
                f"{lt_m} months, so this sale is {verdict}.")
        if not r["long_term"] and r.get("long_term_from"):
            line += f" It turns long-term from {_d(r['long_term_from'])}."
        steps.append(("Holding period", line))

    rate = r.get("rate", "")
    if rate == "exempt":
        steps.append(("Rule applied", "This sale is exempt, so no tax is due. " + " ".join(rule["notes"])))
    else:
        extra = "" if rule["asset"] in ("equity_share", "equity_fund", "equity_fof", "reit_invit") or not rule["notes"] \
            else " " + rule["notes"][-1]
        steps.append(("Rate applied", f"{r['type']} at {rate}." + extra))
        calc = [f"Sale value {_inr(r['sale_value'])} minus cost {_inr(r['cost_used'])}"]
        if r["cost_used"] != r["cost"]:
            calc[0] += (f" (cost changed from {_inr(r['cost'])} by grandfathering or indexation)")
        calc[0] += f" = taxable gain before exemption {_inr(r.get('gain_after_adjustments', r['gain']))}."
        if r["exempt"]:
            calc.append(f"Less the long-term equity exemption used: {_inr(r['exempt'])}.")
        calc.append(f"Taxable gain {_inr(r['taxable_gain'])} at {rate} = {_inr(r['tax'])}; "
                    f"plus 4% cess = {_inr(r['tax_with_cess'])}.")
        steps.append(("Calculation", " ".join(calc)))

    changes: list[str] = []
    gain = sale_value - cost
    if gain > 0 and not r["long_term"] and r.get("long_term_from") and r["long_term_from"] > sell:
        try:
            later = asset_gain_tax(kind, buy, r["long_term_from"], slab_rate_pct=slab_rate_pct,
                                   ltcg_exemption_left=ltcg_exemption_left, cost=cost, sale_value=sale_value,
                                   fmv_31jan2018=fmv_31jan2018, sgb_mode=sgb_mode)
            saved = r["tax_with_cess"] - later["tax_with_cess"]
            line = (f"Selling on or after {_d(r['long_term_from'])} at the same price makes it long-term: tax would be "
                    f"{_inr(later['tax_with_cess'])}")
            line += f", saving {_inr(saved)}." if saved > 0 else "."
            changes.append(line)
        except ValueError:
            pass
    if rule["grandfather"] and fmv_31jan2018 is None and r["long_term"]:
        changes.append("Adding the unit value on 31 January 2018 (from your CAS) can only lower the gain, because cost "
                       "is taken as the higher of actual cost and that value, capped at the sale value.")
    if rule["exemption"] and r["long_term"] and gain > 0:
        changes.append(f"Other long-term equity gains this year use up the same {_inr(rule['exemption'])} exemption. "
                       "Booked gains above it are taxed at the long-term rate.")
    if str(rate).startswith("slab"):
        changes.append(f"This gain is added to your income and taxed at your slab rate ({slab_rate_pct:g}% chosen). "
                       "A lower slab means less tax.")
    elif lt_m is not None and gain < 0:
        changes.append("A loss does not attract tax. It can be set off against gains and carried forward 8 years "
                       "if you file by the due date.")
    if rule["asset"] == "sgb" and sgb_mode == "exchange":
        changes.append("Holding to maturity and redeeming with RBI as the original subscriber would make the gain exempt.")
    return {"steps": steps, "rules": _rule_refs(kind, buy, sell, sgb_mode, r, rule), "what_changes": changes}


# --------------------------------------------------------------------------- #
# Simple capital gains (tools.capital_gains)
# --------------------------------------------------------------------------- #

def explain_cg(cg: dict, asset: str, buy: date, sell: date, buy_value: float, sell_value: float,
               other_ltcg: float = 0) -> dict:
    steps = [("What you sold", f"Bought {_d(buy)}, sold {_d(sell)}. Invested {_inr(buy_value)}, received "
                                f"{_inr(sell_value)}, so the gain is {_inr(cg['gain'])}.")]
    refs: list[tuple[str, str]] = []
    changes: list[str] = []
    if asset == "debt_mf":
        steps.append(("Rule", "Debt fund units bought on or after 1 April 2023 are taxed at your slab rate however "
                              "long you hold them."))
        pct = round(cg["tax"] / cg["gain"] * 100) if cg["gain"] > 0 else 0
        steps.append(("Calculation", f"Gain {_inr(max(cg['gain'], 0))} is added to your income and taxed at a slab rate "
                                      f"of {pct}% (assumed): {_inr(cg['tax'])}; plus 4% cess = {_inr(cg['tax_with_cess'])}."))
        refs.append(("Section 50AA: slab rate, no indexation", "Units bought on or after 1 April 2023"))
        changes.append("A lower slab rate lowers the tax. Holding longer does not change it.")
        return {"steps": steps, "rules": refs, "what_changes": changes}

    long_term = cg["type"] in ("LTCG", "LTCL")
    steps.append(("Holding period", f"Held {cg['holding_months']:.0f} months. Equity counts as long-term when held for "
                                     f"more than 12 months, so this is {'long' if long_term else 'short'}-term."))
    if cg["type"] in ("STCL", "LTCL"):
        steps.append(("Result", "This is a loss, so there is no tax on it. " + cg["rule"] + "."))
        refs.append(("Set-off and carry-forward of capital losses (Sections 70 and 74)", "Carry forward up to 8 years"))
        return {"steps": steps, "rules": refs, "what_changes": ["A short-term loss can be set off against any capital "
                "gain. A long-term loss only against long-term gains."]}
    if cg["type"] == "LTCG":
        steps.append(("Rate applied", f"12.5% on long-term gains above {_inr(LTCG_112A_EXEMPTION)} a year."))
        steps.append(("Calculation",
                      f"Exemption available this year {_inr(max(LTCG_112A_EXEMPTION - other_ltcg, 0))} "
                      f"(after {_inr(other_ltcg)} already booked). Exemption used {_inr(cg['exemption_used'])}. "
                      f"Taxable {_inr(cg['gain'] - cg['exemption_used'])} x 12.5% = {_inr(cg['tax'])}; "
                      f"plus 4% cess = {_inr(cg['tax_with_cess'])}."))
        refs.append(("Section 112A: 12.5% above Rs 1.25 lakh", "Finance (No. 2) Act 2024, sales on or after 23 July 2024"))
        if cg["exemption_left_after"] > 0:
            changes.append(f"You still have {_inr(cg['exemption_left_after'])} of this year's exemption. Booking that "
                           "much more long-term gain would be tax-free.")
    else:
        steps.append(("Rate applied", "20% on short-term gains, with no exemption."))
        steps.append(("Calculation", f"{_inr(cg['gain'])} x 20% = {_inr(cg['tax'])}; plus 4% cess = "
                                      f"{_inr(cg['tax_with_cess'])}."))
        refs.append(("Section 111A: 20% on short-term equity gains", "Finance (No. 2) Act 2024, sales on or after 23 July 2024"))
        days = cg.get("days_until_long_term", 0)
        if days > 0:
            later = round(cg["tax_if_held_long_term"] * 1.04)
            changes.append(f"Waiting {days} more days makes it long-term. At the same price the tax would be "
                           f"{_inr(later)} instead of {_inr(cg['tax_with_cess'])}.")
    return {"steps": steps, "rules": refs, "what_changes": changes}


# --------------------------------------------------------------------------- #
# Old vs new regime
# --------------------------------------------------------------------------- #

def explain_regime(p: TaxProfile, cmp: dict) -> dict:
    """Explain the recommended regime's tax, and why it beat the other one."""
    reg = cmp["recommended"]
    other = "old" if reg == "new" else "new"
    res, oth = cmp[reg], cmp[other]
    steps: list[tuple[str, str]] = []
    gross_line = f"Your income adds up to {_inr(res['gross_total_income'])}"
    steps.append((f"Income ({reg} regime)", gross_line + " across salary, interest and capital gains."))
    ded = res["deductions"]
    if ded:
        names = {"standard_deduction": "standard deduction", "80CCD(2)_employer_nps": "employer NPS (80CCD(2))",
                 "hra_exemption": "HRA exemption", "professional_tax": "professional tax",
                 "home_loan_interest_24b": "home loan interest (24b)", "80C": "80C", "80CCD(1B)": "own NPS (80CCD(1B))",
                 "80D_self": "80D (self)", "80D_parents": "80D (parents)", "80TTA": "80TTA", "80TTB": "80TTB",
                 "other": "other deductions"}
        parts = ", ".join(f"{names.get(k, k)} {_inr(v)}" for k, v in ded.items())
        steps.append(("Deductions", f"Allowed in the {reg} regime: {parts}. Total {_inr(res['total_deductions'])}."))
    else:
        steps.append(("Deductions", f"No deductions apply in the {reg} regime for these inputs."))
    steps.append(("Taxable income", f"{_inr(res['taxable_income'])} after deductions."))
    tax_line = f"Tax on slab income {_inr(res['slab_tax'])}"
    if res["rebate_87a"]:
        limit = REBATE_87A[reg][0]
        tax_line += f", less the Section 87A rebate {_inr(res['rebate_87a'])} (taxable income up to {_inr(limit)})"
    if res["marginal_relief"]:
        tax_line += f", less marginal relief {_inr(res['marginal_relief'])} (so you never pay more than the income above the rebate limit)"
    if res["capital_gains_tax"]:
        tax_line += f", plus capital gains tax {_inr(res['capital_gains_tax'])} at the special rates"
    if res["surcharge"]:
        tax_line += f", plus surcharge {_inr(res['surcharge'])}"
    steps.append(("Tax", tax_line + "."))
    steps.append(("Cess and rounding", f"4% health and education cess {_inr(res['cess'])}. Total {_inr(res['total_tax'])} "
                                           f"after rounding to the nearest Rs 10, an effective rate of {res['effective_rate']}%."))
    steps.append((f"Why {reg} beat {other}", f"The {other} regime would cost {_inr(oth['total_tax'])}, which is "
                                                f"{_inr(cmp['savings'])} more." if cmp["savings"] else
                  "Both regimes cost the same for these inputs."))
    changes: list[str] = []
    be = cmp.get("breakeven_extra_old_deductions")
    if reg == "new" and be:
        changes.append(f"The old regime wins if your deductions rise by about {_inr(be)} (80C, 80D, HRA, home loan "
                       "interest, NPS).")
    if reg == "new":
        gap = max(CAP_80C - p.sec_80c, 0)
        if gap:
            changes.append(f"The 80C limit is {_inr(CAP_80C)}; you have {_inr(gap)} unused. It only helps in the old regime.")
    if reg == "old":
        changes.append("The new regime wins if your deductions fall. It has lower slab rates but allows only the "
                       "standard deduction and employer NPS.")
    taxable_new = cmp["new"]["taxable_income"]
    limit_new = REBATE_87A["new"][0]
    if reg == "new" and taxable_new > limit_new:
        if res["marginal_relief"]:
            changes.append(f"You are only {_inr(taxable_new - limit_new)} above the {_inr(limit_new)} rebate limit, so "
                           f"marginal relief of {_inr(res['marginal_relief'])} caps your slab tax at the income above it.")
        else:
            changes.append(f"The Section 87A rebate gives nil tax up to {_inr(limit_new)} of taxable income. You are "
                           f"{_inr(taxable_new - limit_new)} above it, so the rebate does not apply.")
    elif reg == "new" and taxable_new <= limit_new:
        changes.append(f"You are {_inr(limit_new - taxable_new)} below the {_inr(limit_new)} rebate limit. Section 87A "
                       "wipes out the slab tax up to that limit, but not tax on capital gains at special rates.")
    refs = [(f"New regime slabs: nil to Rs 4 lakh, then 5% to 30% above Rs 24 lakh (Section 115BAC)",
             f"Finance Act 2025, FY {FY}"),
            (f"Standard deduction {_inr(STANDARD_DEDUCTION['new'])} (new) or {_inr(STANDARD_DEDUCTION['old'])} (old)",
             f"FY {FY}"),
            ("Section 87A rebate: up to Rs 60,000 on taxable income up to Rs 12 lakh (new); Rs 12,500 up to Rs 5 lakh (old)",
             f"FY {FY}")]
    return {"steps": steps, "rules": refs, "what_changes": changes}


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #

def to_html(expl: dict) -> str:
    """Safe HTML for the 'Why this number?' panel. All text is generated by this module."""
    from html import escape
    steps = "".join(f'<li><b>{escape(t)}</b><span>{escape(x)}</span></li>' for t, x in expl["steps"])
    out = f'<ol class="why-steps">{steps}</ol>'
    if expl["what_changes"]:
        items = "".join(f"<li>{escape(c)}</li>" for c in expl["what_changes"])
        out += f'<div class="why-box"><div class="why-h">What would change this number</div><ul>{items}</ul></div>'
    if expl["rules"]:
        items = "".join(f"<li>{escape(a)} <em>{escape(b)}</em></li>" for a, b in expl["rules"])
        out += f'<div class="why-box rules"><div class="why-h">Rules used and when they took effect</div><ul>{items}</ul></div>'
    return f'<div class="why">{out}</div>'
