"""Hand-checked cases for FY 2025-26. Each expected value is worked out in the comment."""

import pytest

from itr_copilot.assistant import inr
from itr_copilot.question import find_money
from itr_copilot.investments import elss_tax_saving, sip_future_value
from itr_copilot.tax_engine import TaxProfile, compare_regimes, compute_tax, hra_exemption


def tax(regime, **kw):
    return compute_tax(TaxProfile(**kw), regime).total_tax


def test_new_regime_zero_tax_up_to_12_75_lakh_salary():
    # 12.75L - 75k SD = 12L -> slab tax 60,000 -> rebate 60,000 -> 0
    assert tax("new", salary=1_275_000) == 0


def test_new_regime_marginal_relief_just_above_12_lakh():
    # 13L - 75k = 12.25L; slab tax 63,750; relief caps at 25,000; +4% cess = 26,000
    r = compute_tax(TaxProfile(salary=1_300_000), "new")
    assert r.marginal_relief == 63_750 - 25_000
    assert r.total_tax == 26_000


def test_new_regime_15_lakh():
    # 14.25L: 20,000 + 40,000 + 33,750 = 93,750; cess 3,750 -> 97,500
    assert tax("new", salary=1_500_000) == 97_500


def test_new_regime_25_lakh():
    # 24.25L: 20k+40k+60k+80k+1L + 25k*30%=7,500 -> 3,07,500; cess 12,300 -> 3,19,800
    assert tax("new", salary=2_500_000) == 319_800


def test_old_regime_rebate_up_to_5_lakh():
    # 5.5L - 50k SD = 5L -> tax 12,500 -> rebate -> 0
    assert tax("old", salary=550_000) == 0


def test_old_regime_with_deductions():
    # 15L - 50k - 1.5L - 25k = 12.75L -> 12,500 + 1,00,000 + 82,500 = 1,95,000; cess 7,800 -> 2,02,800
    assert tax("old", salary=1_500_000, sec_80c=150_000, sec_80d_self=25_000) == 202_800


def test_80c_is_capped():
    assert tax("old", salary=1_500_000, sec_80c=300_000) == tax("old", salary=1_500_000, sec_80c=150_000)


def test_new_regime_ignores_80c():
    assert tax("new", salary=1_500_000, sec_80c=150_000) == tax("new", salary=1_500_000)


def test_senior_citizen_old_regime_exemption():
    # 70 years, pension 6L - 50k = 5.5L: 5% of 2L (3L-5L) = 10,000 + 20% of 50k = 10,000 -> 20,000; cess 800
    assert tax("old", age=70, salary=600_000) == 20_800


def test_ltcg_exemption_and_no_rebate_on_capital_gains():
    # Salary 8L (new): slab income 7.25L -> rebate wipes slab tax.
    # LTCG 3L: (3L - 1.25L) * 12.5% = 21,875; cess 875 -> 22,750 (rebate cannot be used)
    r = compute_tax(TaxProfile(salary=800_000, ltcg_112a=300_000), "new")
    assert r.rebate_87a > 0
    assert r.capital_gains_tax == 21_875
    assert r.total_tax == 22_750


def test_stcg_rate():
    # Salary above the exemption, so STCG 1L is taxed in full at 20%: 20,000 + 4% cess
    assert tax("new", salary=1_000_000, stcg_111a=100_000) - tax("new", salary=1_000_000) == 20_800
    # With no other income the unused basic exemption covers it
    assert tax("new", stcg_111a=100_000) == 0


def test_surcharge_above_50_lakh():
    r = compute_tax(TaxProfile(salary=6_000_000), "new")
    assert r.surcharge == round(r.slab_tax * 0.10)


def test_compare_and_breakeven():
    cmp = compare_regimes(TaxProfile(salary=1_500_000))
    assert cmp["recommended"] == "new"
    b = cmp["breakeven_extra_old_deductions"]
    assert b and b > 0
    # With that many extra deductions, old regime is no worse than new
    old = compute_tax(TaxProfile(salary=1_500_000, other_deductions=b), "old").total_tax
    assert old <= cmp["new"]["total_tax"]


def test_hra_exemption_least_of_three():
    # basic 6L, HRA 2.4L, rent 2.4L, metro: min(2.4L, 2.4L-60k=1.8L, 3L) = 1.8L
    assert hra_exemption(600_000, 240_000, 240_000, metro=True) == 180_000


def test_sip_future_value():
    r = sip_future_value(10_000, 12, 10)
    assert r["invested"] == 1_200_000
    assert 2_300_000 < r["future_value"] < 2_350_000  # ~23.23L


def test_elss_saving_old_regime_30_percent_bracket():
    # 18L salary, 80C already 50k; +1L ELSS in 30% bracket -> 30,000 + 4% = 31,200
    r = elss_tax_saving(TaxProfile(salary=1_800_000, sec_80c=50_000), 100_000)
    assert r["saving_old_regime"] == 31_200 and r["saving_new_regime"] == 0


@pytest.mark.parametrize("text,expected", [
    ("12 lakh", 1_200_000), ("Rs 15,00,000", 1_500_000), ("1.5L", 150_000),
    ("1 crore", 10_000_000), ("50k", 50_000),
])
def test_parse_amounts(text, expected):
    assert find_money(text)[0].value == expected


def test_inr_format():
    assert inr(1_234_567) == "Rs 12,34,567"
    assert inr(97_500) == "Rs 97,500"
    assert inr(500) == "Rs 500"
