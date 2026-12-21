"""User-facing tax tools built on the engine, the kind a tax-filing app offers:

- tax_due_or_refund:   compare final tax with TDS / advance tax paid -> refund or payable,
                       plus the advance-tax instalment schedule for next year
- tax_saving_plan:     old-regime headroom in 80C, NPS, 80D and the tax each one saves
- capital_gains:       classify one MF / share sale as STCG or LTCG, tax it, and show
                       how much LTCG can still be booked tax-free this year
- itr_form_finder:     which ITR form (1, 2, 3 or 4) fits the user's income
- late_filing_check:   due date, belated-return deadline, 234F fee, 234A interest

All rules are FY 2025-26 / AY 2026-27. See README "Limitations".
"""

from __future__ import annotations

import math
from dataclasses import asdict
from datetime import date

from .tax_engine import (CAP_80C, CAP_80CCD_1B, LTCG_112A_EXEMPTION, LTCG_112A_RATE, STCG_111A_RATE,
                         TaxProfile, compare_regimes, compute_tax)

# --------------------------------------------------------------------------- #
# Refund / payable and advance tax
# --------------------------------------------------------------------------- #

ADVANCE_TAX_SCHEDULE = [("15 June", 0.15), ("15 September", 0.45), ("15 December", 0.75), ("15 March", 1.00)]


def tax_due_or_refund(p: TaxProfile, regime: str, tds: float, advance_tax_paid: float = 0) -> dict:
    total = compute_tax(p, regime).total_tax
    paid = tds + advance_tax_paid
    balance = total - paid
    out = {
        "regime": regime, "total_tax": total, "taxes_paid": round(paid),
        "refund": round(max(-balance, 0)), "payable": round(max(balance, 0)),
    }
    # Advance tax applies when tax after TDS is Rs 10,000 or more (seniors without
    # business income are exempt). Shown as a plan for the next year.
    after_tds = total - tds
    needs = after_tds >= 10_000 and p.age < 60
    out["advance_tax_needed"] = needs
    out["advance_tax_schedule"] = (
        [{"by": d, "cumulative_pct": int(pct * 100), "cumulative_amount": round(after_tds * pct)}
         for d, pct in ADVANCE_TAX_SCHEDULE] if needs else [])
    return out


# --------------------------------------------------------------------------- #
# Tax-saving planner (old regime)
# --------------------------------------------------------------------------- #

def tax_saving_plan(p: TaxProfile) -> dict:
    """For each common deduction, the unused limit and the old-regime tax it would save.

    Ends with the honest answer: after using all of it, which regime wins?
    """
    base_old = compute_tax(p, "old").total_tax
    senior = p.age >= 60
    options = [
        ("80C", "ELSS, PPF, EPF top-up, life insurance, tax-saver FD", "sec_80c", CAP_80C),
        ("80CCD(1B)", "Your own NPS contribution, over and above 80C", "sec_80ccd_1b", CAP_80CCD_1B),
        ("80D self", "Health insurance for you, spouse and children", "sec_80d_self", 50_000 if senior else 25_000),
        ("80D parents", "Health insurance for your parents", "sec_80d_parents",
         50_000 if p.parents_senior else 25_000),
    ]
    rows, filled = [], asdict(p)
    for name, what, field, cap in options:
        used = getattr(p, field)
        room = max(cap - used, 0)
        if room <= 0:
            rows.append({"section": name, "what": what, "unused_limit": 0, "tax_saved": 0})
            continue
        trial = compute_tax(TaxProfile(**{**asdict(p), field: used + room}), "old").total_tax
        rows.append({"section": name, "what": what, "unused_limit": round(room), "tax_saved": base_old - trial})
        filled[field] = used + room
    after = compare_regimes(TaxProfile(**filled))
    return {
        "old_regime_now": base_old,
        "new_regime": after["new"]["total_tax"],
        "options": rows,
        "old_regime_if_all_used": after["old"]["total_tax"],
        "best_regime_if_all_used": after["recommended"],
        "extra_investment_needed": sum(r["unused_limit"] for r in rows),
    }


# --------------------------------------------------------------------------- #
# Capital gains on one sale
# --------------------------------------------------------------------------- #

def _months_between(a: date, b: date) -> float:
    return (b - a).days / 30.4375


def capital_gains(asset: str, buy_date: date, sell_date: date, buy_value: float, sell_value: float,
                  other_ltcg_this_year: float = 0, slab_rate_pct: float = 30) -> dict:
    """asset: 'equity' (listed shares, equity MFs, equity ETFs) or 'debt_mf' (bought on/after 1 Apr 2023).

    Assumes the sale is in FY 2025-26 (after 23 July 2024 rates) and purchase after 31 Jan 2018
    (no grandfathering). Tax shown before cess and surcharge are added on the total return.
    """
    if sell_date < buy_date:
        raise ValueError("sell date is before buy date")
    gain = sell_value - buy_value
    held = _months_between(buy_date, sell_date)
    out = {"gain": round(gain), "holding_months": round(held, 1)}
    if asset == "debt_mf":
        out.update(type="slab", rule="Debt fund units bought on or after 1 Apr 2023 are taxed at your slab rate (Sec 50AA)",
                   tax=round(max(gain, 0) * slab_rate_pct / 100), exemption_used=0)
        out["tax_with_cess"] = round(out["tax"] * 1.04)
        return out
    long_term = (sell_date - buy_date).days > 365
    if gain <= 0:
        out.update(type="LTCL" if long_term else "STCL", tax=0, exemption_used=0, tax_with_cess=0,
                   rule="A capital loss: it can be set off against gains and carried forward 8 years if you file on time")
        return out
    if long_term:
        exemption_left = max(LTCG_112A_EXEMPTION - other_ltcg_this_year, 0)
        used = min(exemption_left, gain)
        tax = (gain - used) * LTCG_112A_RATE
        out.update(type="LTCG", rule="Held over 12 months: 12.5% on gains above Rs 1.25 lakh a year (Sec 112A)",
                   tax=round(tax), exemption_used=round(used),
                   exemption_left_after=round(exemption_left - used))
    else:
        tax = gain * STCG_111A_RATE
        days_to_lt = 366 - (sell_date - buy_date).days
        out.update(type="STCG", rule="Held 12 months or less: 20% (Sec 111A)", tax=round(tax), exemption_used=0,
                   days_until_long_term=days_to_lt,
                   tax_if_held_long_term=round(max(gain - max(LTCG_112A_EXEMPTION - other_ltcg_this_year, 0), 0)
                                               * LTCG_112A_RATE))
    out["tax_with_cess"] = round(out["tax"] * 1.04)
    return out


# --------------------------------------------------------------------------- #
# ITR form finder
# --------------------------------------------------------------------------- #

def itr_form_finder(*, resident: bool = True, total_income: float = 0, has_salary: bool = True,
                    house_properties: int = 0, capital_gains: str = "none", business: str = "none",
                    foreign_assets: bool = False, director_or_unlisted_shares: bool = False,
                    agricultural_income: float = 0) -> dict:
    """capital_gains: 'none' | 'ltcg_small' (only 112A LTCG up to Rs 1.25 lakh) | 'other'
    business: 'none' | 'presumptive' (44AD/44ADA/44AE) | 'regular'
    """
    reasons = []
    simple = (resident and total_income <= 5_000_000 and house_properties <= 1
              and capital_gains in ("none", "ltcg_small") and not foreign_assets
              and not director_or_unlisted_shares and agricultural_income <= 5_000)
    if not resident:
        reasons.append("non-resident")
    if total_income > 5_000_000:
        reasons.append("income above Rs 50 lakh")
    if house_properties > 1:
        reasons.append("more than one house property")
    if capital_gains == "other":
        reasons.append("short-term gains or LTCG above Rs 1.25 lakh")
    if foreign_assets:
        reasons.append("foreign assets or income")
    if director_or_unlisted_shares:
        reasons.append("director or unlisted shares")
    if agricultural_income > 5_000:
        reasons.append("agricultural income above Rs 5,000")

    if business == "regular":
        form, why = "ITR-3", "You have business or professional income that is not under presumptive taxation."
    elif business == "presumptive":
        if simple:
            form, why = "ITR-4 (Sugam)", "Presumptive business or professional income, and everything else is simple."
        else:
            form, why = "ITR-3", "Presumptive business income, but " + ", ".join(reasons) + " rules out ITR-4."
    elif simple:
        form, why = "ITR-1 (Sahaj)", "Salary or pension, at most one house, interest income, and LTCG up to Rs 1.25 lakh."
    else:
        form, why = "ITR-2", "No business income, but " + ", ".join(reasons) + " rules out ITR-1."
    due = date(2026, 8, 31) if business != "none" else date(2026, 7, 31)
    return {"form": form, "why": why, "due_date": due.isoformat()}


# --------------------------------------------------------------------------- #
# Late filing
# --------------------------------------------------------------------------- #

BELATED_DEADLINE = date(2026, 12, 31)
REVISED_DEADLINE = date(2027, 3, 31)


def late_filing_check(filing_date: date, total_income: float, unpaid_tax: float = 0,
                      has_business_income: bool = False) -> dict:
    """AY 2026-27. Due date 31 Jul 2026 (31 Aug for non-audit business income);
    belated return until 31 Dec 2026; after that, only an updated return (ITR-U)."""
    due = date(2026, 8, 31) if has_business_income else date(2026, 7, 31)
    out = {"due_date": due.isoformat(), "belated_deadline": BELATED_DEADLINE.isoformat()}
    if filing_date <= due:
        out.update(status="on_time", late_fee_234f=0, interest_234a=0,
                   note="On time. You can still revise the return until 31 Mar 2027.")
        return out
    if filing_date > BELATED_DEADLINE:
        out.update(status="itr_u_only", late_fee_234f=None, interest_234a=None,
                   note="The belated deadline has passed. You can file an updated return (ITR-U) within 48 months, "
                        "paying 25% to 70% extra tax depending on how late it is. Refunds can't be claimed in ITR-U.")
        return out
    fee = 1_000 if total_income <= 500_000 else 5_000
    if total_income <= 250_000:
        fee = 0  # no fee if income is below the basic exemption limit
    # 1% per month or part of a month after the due date (due dates fall on a month end)
    months = max((filing_date.year - due.year) * 12 + filing_date.month - due.month, 1)
    interest = round(unpaid_tax * 0.01 * months)
    days_left = (BELATED_DEADLINE - filing_date).days
    out.update(status="belated", late_fee_234f=fee, interest_234a=interest, months_late=months,
               days_left_to_file_belated=days_left,
               note="As a belated return, most losses (other than house property) can't be carried forward.")
    return out
