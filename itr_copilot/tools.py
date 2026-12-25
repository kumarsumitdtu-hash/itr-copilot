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

from dataclasses import asdict
from datetime import date

from .markets import asset_gain_tax, classify
from .tax_engine import CAP_80C, CAP_80CCD_1B, NEW_REGIME_SLABS, TaxProfile, compare_regimes, compute_tax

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

# The page and the assistant use these short names for the two everyday choices.
CG_ASSETS = {"equity": "equity_fund", "debt_mf": "debt_fund"}


def capital_gains(asset: str, buy_date: date, sell_date: date, buy_value: float, sell_value: float,
                  other_ltcg_this_year: float = 0, slab_rate_pct: float = 30,
                  fmv_31jan2018: float | None = None) -> dict:
    """One sale, taxed by the same rules as the "Tax by fund type" page (markets.asset_gain_tax).

    asset: 'equity', 'debt_mf' or any key of markets.ASSETS. Rates and holding periods follow the
    purchase and sale dates. Tax excludes surcharge, which depends on the whole return.
    """
    kind = CG_ASSETS.get(asset, asset)
    exemption = classify(kind, buy_date, sell_date)["exemption"]
    left = max(exemption - other_ltcg_this_year, 0) if exemption else None

    def tax_on(day: date) -> dict:
        return asset_gain_tax(kind, buy_date, day, slab_rate_pct=slab_rate_pct, ltcg_exemption_left=left,
                              cost=buy_value, sale_value=sell_value, fmv_31jan2018=fmv_31jan2018)

    r = tax_on(sell_date)
    loss = r["type"].lower().endswith("loss")
    if r["lt_months"] is None:
        code = "slab"
    elif loss:
        code = "LTCL" if r["long_term"] else "STCL"
    elif r["rate"] == "exempt":
        code = "exempt"
    else:
        code = "LTCG" if r["long_term"] else "STCG"
    out = {"gain": r["gain"], "holding_months": r["months_held"], "type": code, "rate": r.get("rate"),
           "rule": r["note"].rstrip("."), "cost_used": r["cost_used"], "taxable_gain": r["taxable_gain"],
           "exemption_used": r["exempt"], "tax": r["tax"], "tax_with_cess": r["tax_with_cess"],
           "needs_2018_value": buy_date < date(2018, 2, 1) and r["long_term"] and bool(exemption)
           and fmv_31jan2018 is None}
    if code == "LTCG" and exemption:
        out["exemption_left_after"] = round(left - r["exempt"])
    if code == "STCG":
        later = tax_on(r["long_term_from"])
        out.update(days_until_long_term=(r["long_term_from"] - sell_date).days, tax_if_held_long_term=later["tax"])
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
# A belated return can't opt for the old regime, so the new regime's exemption decides whether
# a return (and so a late fee) was due at all.
LATE_FEE_EXEMPTION = NEW_REGIME_SLABS[0][0]
REVISED_FEE_NOTE = ("Revising after 31 Dec 2026 costs a Section 234-I fee: Rs 1,000 if total income is up to "
                    "Rs 5 lakh, otherwise Rs 5,000.")


def late_filing_check(filing_date: date, total_income: float | None, unpaid_tax: float = 0,
                      has_business_income: bool = False) -> dict:
    """AY 2026-27. Due date 31 Jul 2026 (31 Aug for non-audit business income);
    belated return until 31 Dec 2026; after that, only an updated return (ITR-U).

    total_income None means "not known": the fee is then None and the note gives both amounts.
    """
    due = date(2026, 8, 31) if has_business_income else date(2026, 7, 31)
    out = {"due_date": due.isoformat(), "belated_deadline": BELATED_DEADLINE.isoformat()}
    if filing_date <= due:
        out.update(status="on_time", late_fee_234f=0, interest_234a=0,
                   note="On time. You can still revise the return until 31 Mar 2027. " + REVISED_FEE_NOTE)
        return out
    if filing_date > BELATED_DEADLINE:
        out.update(status="itr_u_only", late_fee_234f=None, interest_234a=None,
                   note="The belated deadline has passed. You can file an updated return (ITR-U) within 48 months, "
                        "paying 25% to 70% extra tax depending on how late it is. Refunds can't be claimed in ITR-U.")
        return out
    note = ("As a belated return, most losses (other than house property) can't be carried forward, and you can't "
            "choose the old regime.")
    if total_income is None:
        fee = None
        note = ("The fee depends on total income: Rs 1,000 up to Rs 5 lakh, Rs 5,000 above it, and nil up to the "
                "Rs 4 lakh basic exemption. ") + note
    elif total_income <= LATE_FEE_EXEMPTION:
        fee = 0
    else:
        fee = 1_000 if total_income <= 500_000 else 5_000
    # 1% per month or part of a month after the due date (due dates fall on a month end)
    months = max((filing_date.year - due.year) * 12 + filing_date.month - due.month, 1)
    interest = round(unpaid_tax * 0.01 * months)
    out.update(status="belated", late_fee_234f=fee, interest_234a=interest, months_late=months,
               days_left_to_file_belated=(BELATED_DEADLINE - filing_date).days, note=note)
    return out
