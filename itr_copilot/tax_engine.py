"""Deterministic Indian income-tax engine for FY 2025-26 (AY 2026-27).

This is the "source of truth" for every number the assistant says. The LLM is
never allowed to do arithmetic: it extracts a profile, this module computes,
and the answer quotes these results.

Scope (deliberately limited, see README "Limitations"):
- Resident individuals, Income-tax Act 1961 rules as amended by Finance Act 2025.
- Old vs new regime (Section 115BAC), standard deduction, common Chapter VI-A
  deductions, Section 87A rebate (with new-regime marginal relief), surcharge,
  4% health & education cess.
- Equity capital gains at special rates (111A STCG 20%, 112A LTCG 12.5% above
  Rs 1.25 lakh), after any basic exemption the slab income leaves unused.
- Marginal relief where surcharge starts (Rs 50 lakh, 1 crore, 2 crore, 5 crore).
Not covered: business income, losses, AMT, non-residents.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict

FY = "2025-26"
AY = "2026-27"

# (upper limit of slab, rate). None = no upper limit.
NEW_REGIME_SLABS = [
    (400_000, 0.00),
    (800_000, 0.05),
    (1_200_000, 0.10),
    (1_600_000, 0.15),
    (2_000_000, 0.20),
    (2_400_000, 0.25),
    (None, 0.30),
]


def old_regime_slabs(age: int):
    exemption = 250_000
    if age >= 80:
        exemption = 500_000
    elif age >= 60:
        exemption = 300_000
    slabs = [(exemption, 0.0)]
    if exemption < 500_000:
        slabs.append((500_000, 0.05))
    slabs += [(1_000_000, 0.20), (None, 0.30)]
    return slabs


STANDARD_DEDUCTION = {"new": 75_000, "old": 50_000}
REBATE_87A = {"new": (1_200_000, 60_000), "old": (500_000, 12_500)}
LTCG_112A_EXEMPTION = 125_000
LTCG_112A_RATE = 0.125
STCG_111A_RATE = 0.20
CESS_RATE = 0.04

CAP_80C = 150_000
CAP_80CCD_1B = 50_000
CAP_HOME_LOAN_INTEREST = 200_000  # self-occupied property, old regime only


@dataclass
class TaxProfile:
    """Inputs for one taxpayer. All amounts in rupees, for the full year."""

    age: int = 30
    salary: float = 0.0                 # gross salary after HRA exemption
    other_income: float = 0.0           # interest, rent net of 30%, etc. (slab-rate income)
    savings_interest: float = 0.0       # savings bank interest (80TTA/80TTB in old regime)
    stcg_111a: float = 0.0              # short-term gains on listed equity / equity MF
    ltcg_112a: float = 0.0              # long-term gains on listed equity / equity MF
    # Old-regime-only deductions
    hra_exemption: float = 0.0
    sec_80c: float = 0.0                # EPF, PPF, ELSS, life insurance, principal repayment...
    sec_80d_self: float = 0.0
    sec_80d_parents: float = 0.0
    parents_senior: bool = False
    sec_80ccd_1b: float = 0.0           # own NPS contribution over 80C
    home_loan_interest: float = 0.0     # Section 24(b), self-occupied
    professional_tax: float = 0.0
    other_deductions: float = 0.0       # 80E, 80G etc., taken at face value
    # Allowed in BOTH regimes
    employer_nps_80ccd_2: float = 0.0

    @classmethod
    def from_dict(cls, d: dict) -> "TaxProfile":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__ and v is not None}
        return cls(**known)


@dataclass
class TaxResult:
    regime: str
    gross_total_income: float
    deductions: dict = field(default_factory=dict)
    total_deductions: float = 0.0
    taxable_income: float = 0.0          # total income incl. special-rate gains
    slab_income: float = 0.0
    slab_tax: float = 0.0
    rebate_87a: float = 0.0
    marginal_relief: float = 0.0
    basic_exemption_against_gains: float = 0.0  # unused basic exemption set against 111A/112A gains
    capital_gains_tax: float = 0.0
    surcharge: float = 0.0               # after marginal relief
    surcharge_relief: float = 0.0        # marginal relief already taken off the surcharge
    cess: float = 0.0
    total_tax: float = 0.0
    effective_rate: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


def slab_tax(income: float, slabs) -> float:
    tax, lower = 0.0, 0.0
    for upper, rate in slabs:
        if income <= lower:
            break
        top = income if upper is None else min(income, upper)
        tax += (top - lower) * rate
        if upper is None:
            break
        lower = upper
    return tax


def _surcharge_rate(total_income: float, slab_income: float, regime: str) -> float:
    """The 25% and 37% rates look only at income other than 111A/112A gains."""
    if slab_income > 50_000_000:
        return 0.25 if regime == "new" else 0.37
    if slab_income > 20_000_000:
        return 0.25
    if total_income > 10_000_000:
        return 0.15
    if total_income > 5_000_000:
        return 0.10
    return 0.0


def _tax_parts(slab_income: float, stcg: float, ltcg: float, regime: str, age: int) -> dict:
    """Tax and surcharge before cess, and before marginal relief on the surcharge."""
    slabs = NEW_REGIME_SLABS if regime == "new" else old_regime_slabs(age)
    taxable = slab_income + stcg + ltcg
    s_tax = slab_tax(slab_income, slabs)

    # A resident's unused basic exemption reduces 111A/112A gains (provisos to those sections).
    # It goes against short-term gains first because they are taxed at the higher rate.
    unused = max(slabs[0][0] - slab_income, 0)
    from_st = min(unused, stcg)
    from_lt = min(unused - from_st, ltcg)
    st_tax = (stcg - from_st) * STCG_111A_RATE
    lt_tax = max(ltcg - from_lt - LTCG_112A_EXEMPTION, 0) * LTCG_112A_RATE

    # Section 87A. New regime: slab tax only. Old regime: also 111A tax, never 112A tax.
    limit, max_rebate = REBATE_87A[regime]
    rebate = rebate_st = 0.0
    if taxable <= limit:
        rebate = min(s_tax, max_rebate)
        if regime == "old":
            rebate_st = min(max_rebate - rebate, st_tax)

    # New-regime marginal relief just above Rs 12 lakh: slab tax cannot exceed the total income
    # above Rs 12 lakh. Gains count towards that income, but tax on them gets no relief.
    s_after = s_tax - rebate
    relief = max(s_after - (taxable - limit), 0) if regime == "new" and taxable > limit else 0.0
    s_after -= relief
    cg_tax = st_tax - rebate_st + lt_tax

    rate = _surcharge_rate(taxable, slab_income, regime)
    return {"slab_tax": s_tax, "rebate": rebate + rebate_st, "relief": relief, "slab_after": s_after,
            "exemption_on_gains": from_st + from_lt, "cg_tax": cg_tax,
            "surcharge": s_after * rate + cg_tax * min(rate, 0.15)}


def _surcharge_relief(slab_income: float, stcg: float, ltcg: float, regime: str, age: int, parts: dict) -> float:
    """Marginal relief: crossing a surcharge threshold can't cost more than the income above it.

    Tax at the threshold is worked out by taking the excess off slab income first, then
    long-term, then short-term gains.
    """
    due = parts["slab_after"] + parts["cg_tax"] + parts["surcharge"]
    cap = due
    total = slab_income + stcg + ltcg
    for threshold, measured in ((5_000_000, total), (10_000_000, total),
                                (20_000_000, slab_income), (50_000_000, slab_income)):
        excess = measured - threshold
        if excess <= 0:
            continue
        from_slab = min(excess, slab_income)
        from_lt = min(excess - from_slab, ltcg)
        at = _tax_parts(slab_income - from_slab, stcg - (excess - from_slab - from_lt), ltcg - from_lt, regime, age)
        cap = min(cap, at["slab_after"] + at["cg_tax"] + at["surcharge"] + excess)
    return min(due - cap, parts["surcharge"])


def _deductions(p: TaxProfile, regime: str) -> dict:
    d = {}
    if p.salary > 0:
        d["standard_deduction"] = min(p.salary, STANDARD_DEDUCTION[regime])
    d["80CCD(2)_employer_nps"] = p.employer_nps_80ccd_2
    if regime == "old":
        senior = p.age >= 60
        d["professional_tax"] = min(p.professional_tax, 2_500)
        d["home_loan_interest_24b"] = min(p.home_loan_interest, CAP_HOME_LOAN_INTEREST)
        d["80C"] = min(p.sec_80c, CAP_80C)
        d["80CCD(1B)"] = min(p.sec_80ccd_1b, CAP_80CCD_1B)
        d["80D_self"] = min(p.sec_80d_self, 50_000 if senior else 25_000)
        d["80D_parents"] = min(p.sec_80d_parents, 50_000 if p.parents_senior else 25_000)
        if senior:
            d["80TTB"] = min(p.savings_interest, 50_000)
        else:
            d["80TTA"] = min(p.savings_interest, 10_000)
        d["other"] = p.other_deductions
    return {k: round(v) for k, v in d.items() if v}


def compute_tax(p: TaxProfile, regime: str) -> TaxResult:
    if regime not in ("old", "new"):
        raise ValueError("regime must be 'old' or 'new'")
    salary_net = p.salary - (p.hra_exemption if regime == "old" else 0)
    normal_income = max(salary_net, 0) + p.other_income + p.savings_interest
    gross = normal_income + p.stcg_111a + p.ltcg_112a + (p.hra_exemption if regime == "old" else 0)

    deductions = _deductions(p, regime)
    total_ded = sum(deductions.values())
    # HRA exemption is shown as a deduction for readability.
    if regime == "old" and p.hra_exemption:
        deductions = {"hra_exemption": round(p.hra_exemption), **deductions}

    slab_income = max(normal_income - total_ded, 0)
    taxable = slab_income + p.stcg_111a + p.ltcg_112a
    t = _tax_parts(slab_income, p.stcg_111a, p.ltcg_112a, regime, p.age)
    s_relief = _surcharge_relief(slab_income, p.stcg_111a, p.ltcg_112a, regime, p.age, t)
    surcharge = t["surcharge"] - s_relief
    before_cess = t["slab_after"] + t["cg_tax"] + surcharge
    cess = before_cess * CESS_RATE
    total = before_cess + cess
    total = round(total / 10) * 10  # Section 288B: round to nearest Rs 10

    return TaxResult(
        regime=regime,
        gross_total_income=round(gross),
        deductions=deductions,
        total_deductions=round(total_ded + (p.hra_exemption if regime == "old" else 0)),
        taxable_income=round(taxable),
        slab_income=round(slab_income),
        slab_tax=round(t["slab_tax"]),
        rebate_87a=round(t["rebate"]),
        marginal_relief=round(t["relief"]),
        basic_exemption_against_gains=round(t["exemption_on_gains"]),
        capital_gains_tax=round(t["cg_tax"]),
        surcharge=round(surcharge),
        surcharge_relief=round(s_relief),
        cess=round(cess),
        total_tax=total,
        effective_rate=round(total / gross * 100, 2) if gross else 0.0,
    )


def compare_regimes(p: TaxProfile) -> dict:
    old, new = compute_tax(p, "old"), compute_tax(p, "new")
    better = "new" if new.total_tax <= old.total_tax else "old"
    return {
        "old": old.to_dict(),
        "new": new.to_dict(),
        "recommended": better,
        "savings": abs(old.total_tax - new.total_tax),
        "breakeven_extra_old_deductions": breakeven_deductions(p),
    }


def breakeven_deductions(p: TaxProfile) -> float | None:
    """Extra old-regime deductions needed for the old regime to match the new one.

    Returns 0 if old is already cheaper or equal, None if even an extra
    Rs 10 lakh of deductions would not be enough. Useful product insight:
    'you'd need Rs X more in 80C/80D/HRA for the old regime to win'.
    """
    new_tax = compute_tax(p, "new").total_tax
    if compute_tax(p, "old").total_tax <= new_tax:
        return 0
    lo, hi = 0.0, 1_000_000.0
    test = TaxProfile(**{**asdict(p), "other_deductions": p.other_deductions + hi})
    if compute_tax(test, "old").total_tax > new_tax:
        return None
    for _ in range(40):
        mid = (lo + hi) / 2
        test = TaxProfile(**{**asdict(p), "other_deductions": p.other_deductions + mid})
        if compute_tax(test, "old").total_tax <= new_tax:
            hi = mid
        else:
            lo = mid
    return round(hi / 1000) * 1000


def hra_exemption(basic_da: float, hra_received: float, rent_paid: float, metro: bool) -> float:
    """Section 10(13A): least of actual HRA, rent - 10% of basic, 50%/40% of basic."""
    return max(0.0, min(hra_received, rent_paid - 0.10 * basic_da, (0.50 if metro else 0.40) * basic_da))


if __name__ == "__main__":
    import json

    demo = TaxProfile(salary=1_500_000, sec_80c=150_000, sec_80d_self=25_000, hra_exemption=120_000)
    print(json.dumps(compare_regimes(demo), indent=2))
