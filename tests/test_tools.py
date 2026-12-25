from datetime import date

from itr_copilot.tax_engine import TaxProfile
from itr_copilot.tools import capital_gains, itr_form_finder, late_filing_check, tax_due_or_refund, tax_saving_plan


def test_refund_when_tds_exceeds_tax():
    r = tax_due_or_refund(TaxProfile(salary=1_500_000), "new", tds=110_000)
    assert r["total_tax"] == 97_500 and r["refund"] == 12_500 and r["payable"] == 0


def test_payable_and_advance_tax_schedule():
    r = tax_due_or_refund(TaxProfile(salary=2_500_000), "new", tds=200_000)
    assert r["payable"] == 119_800
    assert r["advance_tax_needed"]
    assert [s["cumulative_pct"] for s in r["advance_tax_schedule"]] == [15, 45, 75, 100]
    assert r["advance_tax_schedule"][-1]["cumulative_amount"] == 119_800


def test_tax_saving_plan_30pct_bracket():
    plan = tax_saving_plan(TaxProfile(salary=2_000_000, sec_80c=50_000))
    by = {o["section"]: o for o in plan["options"]}
    assert by["80C"]["unused_limit"] == 100_000
    assert by["80C"]["tax_saved"] == 31_200          # 1L x 30% x 1.04
    assert by["80CCD(1B)"]["tax_saved"] == 15_600    # 50k x 30% x 1.04
    assert plan["best_regime_if_all_used"] == "new"  # 20L with only these: new still wins


def test_ltcg_uses_exemption():
    r = capital_gains("equity", date(2023, 5, 1), date(2025, 10, 1), 300_000, 500_000)
    assert r["type"] == "LTCG" and r["gain"] == 200_000
    assert r["exemption_used"] == 125_000 and r["tax"] == 9_375  # 75k x 12.5%


def test_ltcg_exemption_shared_across_year():
    r = capital_gains("equity", date(2023, 5, 1), date(2025, 10, 1), 100_000, 200_000, other_ltcg_this_year=100_000)
    assert r["exemption_used"] == 25_000 and r["tax"] == 9_375


def test_stcg_and_wait_hint():
    r = capital_gains("equity", date(2025, 6, 1), date(2025, 12, 1), 100_000, 150_000)
    assert r["type"] == "STCG" and r["tax"] == 10_000
    assert r["days_until_long_term"] > 0 and r["tax_if_held_long_term"] == 0


def test_debt_fund_slab():
    r = capital_gains("debt_mf", date(2024, 1, 1), date(2025, 9, 1), 100_000, 120_000, slab_rate_pct=20)
    assert r["type"] == "slab" and r["tax"] == 4_000


def test_loss():
    assert capital_gains("equity", date(2025, 1, 1), date(2025, 6, 1), 100_000, 80_000)["type"] == "STCL"


def test_itr_forms():
    assert itr_form_finder(total_income=1_500_000, house_properties=1, capital_gains="ltcg_small")["form"].startswith("ITR-1")
    assert itr_form_finder(total_income=1_500_000, capital_gains="other")["form"] == "ITR-2"
    assert itr_form_finder(total_income=6_000_000)["form"] == "ITR-2"
    assert itr_form_finder(business="presumptive", total_income=1_000_000)["form"].startswith("ITR-4")
    assert itr_form_finder(business="presumptive", capital_gains="other")["form"] == "ITR-3"
    assert itr_form_finder(business="regular")["form"] == "ITR-3"


def test_late_filing():
    assert late_filing_check(date(2026, 7, 20), 1_000_000)["status"] == "on_time"
    r = late_filing_check(date(2026, 12, 21), 1_000_000, unpaid_tax=20_000)
    assert r["status"] == "belated" and r["late_fee_234f"] == 5_000
    assert r["months_late"] == 5 and r["interest_234a"] == 1_000 and r["days_left_to_file_belated"] == 10
    assert late_filing_check(date(2026, 9, 10), 450_000)["late_fee_234f"] == 1_000
    assert late_filing_check(date(2026, 9, 10), 400_000)["late_fee_234f"] == 0   # within the basic exemption
    assert late_filing_check(date(2027, 1, 5), 1_000_000)["status"] == "itr_u_only"
    assert late_filing_check(date(2026, 8, 20), 1_000_000, has_business_income=True)["status"] == "on_time"
