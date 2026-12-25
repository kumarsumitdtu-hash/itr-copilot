"""One test per defect found in the December 2026 review, so none of them can come back unnoticed."""
import random
from datetime import date

import pytest

from itr_copilot.assistant import BaselineAssistant, run_tools
from itr_copilot.cas import cas_to_csv
from itr_copilot.compliance import decode_notice
from itr_copilot.explain import explain_cg
from itr_copilot.fundtype import guess_fund_type
from itr_copilot.markets import asset_gain_tax
from itr_copilot.portfolio import Lot, Realised, harvest_plan, summarise
from itr_copilot.question import find_money, read_figures, read_sale
from itr_copilot.statements import parse_statement, set_fund_types
from itr_copilot.tax_engine import TaxProfile, compute_tax
from itr_copilot.tools import capital_gains, late_filing_check

TODAY = date(2026, 12, 25)


def new(**kw):
    return compute_tax(TaxProfile(**kw), "new").total_tax


# --- tax engine -------------------------------------------------------------------------------------

def test_a_small_gain_does_not_remove_relief_above_12_lakh():
    assert new(salary=1_285_000) == new(salary=1_285_000, ltcg_112a=1) == 10_400
    assert new(salary=1_285_000, ltcg_112a=5_000) == 15_600   # relief grows by the gain itself, plus cess


def test_surcharge_marginal_relief_matches_cleartax_example():
    # Taxable income Rs 51 lakh: ClearTax works this out as Rs 12,27,200
    assert new(salary=5_175_000) == 1_227_200


def test_unused_basic_exemption_covers_gains():
    assert new(ltcg_112a=500_000) == 0          # 5L - 4L exemption = 1L, inside the 1.25L LTCG exemption
    assert new(stcg_111a=500_000) == 20_800     # (5L - 4L) at 20% + cess
    assert new(ltcg_112a=300_000, salary=1_275_000) == 85_150


def test_the_higher_surcharge_rates_ignore_equity_gains():
    r = compute_tax(TaxProfile(other_income=1_000_000, ltcg_112a=60_000_000), "old")
    assert r.surcharge == pytest.approx((r.slab_tax + r.capital_gains_tax) * 0.15, abs=2)


def test_extra_salary_never_costs_more_than_itself_in_the_new_regime():
    rng = random.Random(1)
    for _ in range(4000):
        base = rng.choice([1_275_000, 5_075_000, 10_075_000, 20_075_000]) + rng.randrange(-50_000, 400_000, 10)
        extra = rng.randrange(1_000, 60_000, 10)
        diff = new(salary=base + extra) - new(salary=base)
        assert -10 <= diff <= extra * 1.04 + 10, (base, extra, diff)


# --- capital gains page and assistant use the same rules as the fund-type page -----------------------

@pytest.mark.parametrize("short,full", [("equity", "equity_fund"), ("debt_mf", "debt_fund")])
@pytest.mark.parametrize("buy,sell", [(date(2016, 6, 1), date(2025, 10, 1)), (date(2020, 6, 1), date(2025, 10, 1)),
                                      (date(2022, 1, 1), date(2024, 5, 1)), (date(2024, 1, 1), date(2024, 5, 1)),
                                      (date(2024, 1, 1), date(2026, 5, 1))])
def test_capital_gains_agrees_with_fund_type_rules(short, full, buy, sell):
    a = capital_gains(short, buy, sell, 200_000, 600_000, slab_rate_pct=20, fmv_31jan2018=300_000)
    b = asset_gain_tax(full, buy, sell, slab_rate_pct=20, cost=200_000, sale_value=600_000, fmv_31jan2018=300_000)
    assert (a["tax"], a["cost_used"], a["rate"]) == (b["tax"], b["cost_used"], b["rate"])


def test_2018_value_lowers_the_tax_and_reaches_the_explanation():
    args = ("equity", date(2016, 6, 1), date(2025, 10, 1), 100_000, 600_000)
    assert capital_gains(*args)["needs_2018_value"]
    r = capital_gains(*args, fmv_31jan2018=300_000)
    assert r["cost_used"] == 300_000 and r["tax"] < capital_gains(*args)["tax"]
    assert "3,00,000" in str(explain_cg(r, *args, fmv_31jan2018=300_000))


# --- late filing ------------------------------------------------------------------------------------

def test_late_fee_when_income_is_unknown_or_below_the_exemption():
    r = late_filing_check(TODAY, None)
    assert r["late_fee_234f"] is None and "Rs 1,000" in r["note"] and "Rs 5,000" in r["note"]
    assert late_filing_check(TODAY, 390_000)["late_fee_234f"] == 0
    assert "old regime" in late_filing_check(TODAY, 900_000)["note"]


# --- harvesting -------------------------------------------------------------------------------------

def booked(stcg=0, ltcg=0):
    return [Realised("x", 1, TODAY, TODAY, 0, g, lt) for g, lt in ((stcg, False), (ltcg, True)) if g]


def test_long_term_loss_is_not_sold_against_short_term_gains():
    plan = harvest_plan([Lot("A", 100, date(2023, 1, 1), 200)], {"A": 100}, TODAY, booked(stcg=60_000))
    assert plan.loss_harvest == []


def test_only_as_much_loss_as_is_useful_is_booked():
    plan = harvest_plan([Lot("A", 1000, date(2026, 6, 1), 200)], {"A": 100}, TODAY, booked(stcg=20_000))
    assert plan.loss_harvest[0]["loss"] == 20_000 and plan.loss_harvest[0]["units"] == 200 and plan.tax_after == 0


def test_no_loss_is_booked_against_gains_the_exemption_already_covers():
    plan = harvest_plan([Lot("A", 100, date(2026, 6, 1), 200)], {"A": 100}, TODAY, booked(ltcg=100_000))
    assert plan.loss_harvest == []


def test_harvesting_never_raises_tax_or_wastes_a_loss():
    rng = random.Random(5)
    for _ in range(600):
        lots = [Lot(rng.choice("AB"), rng.randint(1, 2000), date(rng.randint(2019, 2026), rng.randint(1, 11), 5),
                    rng.randint(20, 300)) for _ in range(rng.randint(1, 5))]
        done = booked(rng.choice([0, 40_000, 200_000]), rng.choice([0, 90_000, 400_000]))
        plan = harvest_plan(lots, {"A": rng.randint(20, 300), "B": rng.randint(20, 300)}, TODAY, done)
        assert plan.tax_after <= plan.tax_before + 1
        if plan.loss_harvest:
            assert plan.tax_after < plan.tax_before


# --- statements ------------------------------------------------------------------------------------

STATEMENT = """date,scheme,transaction,units,nav
2024-05-01,HDFC Liquid Fund,Purchase,1000,100
2026-06-01,HDFC Liquid Fund,Redemption,1000,600
2025-05-01,Flexi Cap Fund,Purchase,100,50
2026-08-01,Flexi Cap Fund,SIP Purchase,10,60
2026-08-04,Flexi Cap Fund,SIP Purchase Rejected,10,60
"""


def test_debt_funds_are_kept_out_of_the_equity_plan():
    res = parse_statement(STATEMENT, TODAY)
    assert res.fund_types == {"HDFC Liquid Fund": "debt_fund", "Flexi Cap Fund": "equity_fund"}
    plan = harvest_plan(res.lots, res.last_nav, TODAY, res.realised_this_fy)
    assert plan.tax_before == 0 and any("HDFC Liquid Fund" in n for n in plan.notes)
    set_fund_types(res, {"HDFC Liquid Fund": "equity_fund"})      # the user can correct the guess
    assert harvest_plan(res.lots, res.last_nav, TODAY, res.realised_this_fy).tax_before > 0


def test_a_rejected_purchase_cancels_the_original():
    res = parse_statement(STATEMENT, TODAY)
    assert sum(l.units for l in res.lots if l.fund == "Flexi Cap Fund") == 100
    assert any("cancels row 5" in w for w in res.warnings)


def test_a_reversal_with_no_match_is_reported_not_counted():
    res = parse_statement("date,scheme,transaction,units,nav\n2025-05-01,A Fund,Purchase,100,50\n"
                          "2026-08-04,A Fund,SIP Reversal,7,60\n", TODAY)
    assert sum(l.units for l in res.lots) == 100 and any("No matching" in w for w in res.warnings)


def test_a_rejected_row_in_a_cas_pdf_is_not_a_redemption():
    text = ("ABC1-Flexi Cap Fund ISIN: INF000\n01-Aug-2026 SIP Purchase 600.00 10.000 60.0000 10.000\n"
            "04-Aug-2026 SIP Purchase Rejected (600.00) (10.000) 60.0000 0.000\n")
    res = parse_statement(cas_to_csv(text)[0], TODAY)
    assert res.lots == [] and res.realised == []


@pytest.mark.parametrize("name,kind", [
    ("Parag Parikh Flexi Cap Fund", "equity_fund"), ("ICICI Prudential Liquid Fund", "debt_fund"),
    ("Kotak Equity Arbitrage Fund", "equity_fund"), ("SBI Gold Fund", "gold_intl_fund"),
    ("HDFC Balanced Advantage Fund", "hybrid_fund"), ("Mirae Asset Tax Saver Fund", "equity_fund"),
])
def test_fund_type_guess(name, kind):
    assert guess_fund_type(name) == kind


# --- notices --------------------------------------------------------------------------------------

def test_section_numbers_inside_amounts_and_dates_are_not_notices():
    assert decode_notice("Demand notice for Rs 1,56,000") is None
    assert decode_notice("Order dated 14.8.2025 ref 11482") is None
    assert decode_notice("Notice u/s 148")["section"] == "148"


# --- offline assistant ------------------------------------------------------------------------------

def ask(q):
    return BaselineAssistant().answer(q, TODAY)


def test_amounts_are_read_with_their_labels():
    want = {"salary": 1_800_000, "sec_80c": 150_000, "home_loan_interest": 200_000}
    assert read_figures("My salary is 18 lakh with 1.5 lakh 80C and 2 lakh home loan interest").profile == want
    assert read_figures("salary 18 lakh 80C 1.5 lakh home loan interest 2 lakh").profile == want
    assert read_figures("18 lakh salary, 1.5 lakh in 80C, 2 lakh interest on home loan").profile == want


def test_years_percentages_and_sections_are_not_amounts():
    assert find_money("slabs for FY 2025-26, sold in 2024 at 12% under section 143(1) for 10 years") == []


def test_the_default_question_uses_the_deductions():
    a = ask("My salary is 18 lakh with 1.5 lakh 80C and 2 lakh home loan interest. Old or new?")
    want = compute_tax(TaxProfile(salary=1_800_000, sec_80c=150_000, home_loan_interest=200_000), "old").total_tax
    assert a.calc["old"]["total_tax"] == want and "2,41,800" in a.text


@pytest.mark.parametrize("q", ["My salary is 15 lakh and I got a home loan of 40 lakh. Old or new?",
                               "HRA received 2.4 lakh, salary 14 lakh, which regime?",
                               "My CTC went from 12 lakh to 15 lakh. How much tax will I pay?"])
def test_it_declines_when_an_amount_is_unclear(q):
    a = ask(q)
    assert a.calc is None and "couldn't tell" in a.text


@pytest.mark.parametrize("q", ["What are the new tax regime slabs for FY 2025-26?", "How are debt mutual funds bought in 2024 taxed?",
                               "how much tax do i pay"])
def test_a_question_without_income_never_gets_a_tax_figure(q):
    assert ask(q).calc is None and "Your tax under" not in ask(q).text


def test_monthly_salary_is_annualised():
    assert ask("I make 2 lakh a month. Estimate my tax under the new regime.").calc["total_tax"] == new(salary=2_400_000)


def test_a_described_sale_is_computed_or_declined():
    q = "I sold Infosys shares on 5 March 2026 for 4,00,000 that I bought on 1 Feb 2024 for 2,50,000. tax?"
    assert read_sale(q) == {"buy_date": date(2024, 2, 1), "sell_date": date(2026, 3, 5), "buy_value": 250_000, "sell_value": 400_000}
    assert ask(q).calc["tax_with_cess"] == 3_250
    assert ask("I sold my gold fund for 5 lakh, tax?").calc is None


def test_notice_policy_explains_but_hands_scrutiny_to_a_ca():
    assert "Defective" in ask("Got notice under section 139(9), what does it mean?").text
    a = ask("I got a scrutiny notice under 143(2). What do I do?")
    assert a.escalated and "CA" in a.text


def test_tools_return_nothing_without_income():
    for intent in ("tax_calculation", "regime_comparison"):
        assert run_tools(intent, {}, {}, None) is None
    assert run_tools("late_filing", {}, {}, None, {"late": {}}, TODAY)["late_fee_234f"] is None


def test_late_fee_uses_income_after_the_standard_deduction():
    r = run_tools("late_filing", {"salary": 560_000}, {}, None, {"late": {}}, TODAY)
    assert r["late_fee_234f"] == 1_000   # 5.6L salary is 4.85L total income
