"""Small mutual-fund helpers the assistant can call (SIP maths, ELSS benefit)."""

from __future__ import annotations

from dataclasses import asdict

from .tax_engine import TaxProfile, compute_tax


def sip_future_value(monthly: float, annual_return_pct: float, years: float) -> dict:
    """Future value of a monthly SIP, contributions at the start of each month."""
    r = annual_return_pct / 100 / 12
    n = round(years * 12)
    fv = monthly * n if r == 0 else monthly * (((1 + r) ** n - 1) / r) * (1 + r)
    invested = monthly * n
    return {"invested": round(invested), "future_value": round(fv), "gain": round(fv - invested)}


def elss_tax_saving(p: TaxProfile, elss_amount: float) -> dict:
    """Tax saved in the OLD regime by adding an ELSS investment to 80C.

    In the new regime ELSS gives no deduction, so the saving there is zero.
    """
    before = compute_tax(p, "old").total_tax
    after = compute_tax(TaxProfile(**{**asdict(p), "sec_80c": p.sec_80c + elss_amount}), "old").total_tax
    headroom = max(0, 150_000 - p.sec_80c)
    return {
        "old_regime_tax_before": before,
        "old_regime_tax_after": after,
        "saving_old_regime": before - after,
        "saving_new_regime": 0,
        "unused_80c_headroom": headroom,
        "lock_in_years": 3,
    }


def direct_vs_regular(monthly_sip: float, lumpsum: float, gross_return_pct: float, years: int,
                      direct_ter_pct: float = 0.6, regular_ter_pct: float = 1.6) -> dict:
    """Corpus in the direct vs regular plan of the same fund.

    Both plans hold the same portfolio; the regular plan's expense ratio is higher
    because it includes distributor commission. Returns are gross of expenses.
    """
    def corpus(ter: float) -> float:
        r = (gross_return_pct - ter) / 100 / 12
        n = years * 12
        sip = monthly_sip * (((1 + r) ** n - 1) / r) * (1 + r) if r else monthly_sip * n
        return sip + lumpsum * (1 + r) ** n

    d, rg = corpus(direct_ter_pct), corpus(regular_ter_pct)
    invested = monthly_sip * years * 12 + lumpsum
    return {"invested": round(invested), "direct": round(d), "regular": round(rg),
            "difference": round(d - rg), "difference_pct_of_regular": round((d - rg) / rg * 100, 1)}
