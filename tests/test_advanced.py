from datetime import date

import pytest

from itr_copilot.compliance import SAMPLE_FORM16, decode_notice, parse_form16, reconcile_ais
from itr_copilot.investments import direct_vs_regular
from itr_copilot.portfolio import Lot, harvest_plan, is_long_term, redeem_fifo, summarise, tax_on_gains


def test_long_term_boundary():
    assert not is_long_term(date(2025, 1, 10), date(2026, 1, 10))  # exactly 12 months: short
    assert is_long_term(date(2025, 1, 10), date(2026, 1, 11))


def test_fifo_takes_oldest_first():
    lots = [Lot("A", 100, date(2024, 1, 1), 10), Lot("A", 100, date(2026, 6, 1), 20)]
    legs = redeem_fifo(lots, "A", 150, date(2026, 12, 1), 25)
    assert [l.units for l in legs] == [100, 50]
    assert legs[0].long_term and not legs[1].long_term
    assert legs[0].gain == 1500 and legs[1].gain == 250


def test_redeem_more_than_held():
    with pytest.raises(ValueError):
        redeem_fifo([Lot("A", 10, date(2024, 1, 1), 10)], "A", 11, date(2026, 1, 1), 12)


def test_grandfathering():
    # bought 2016 at 50, NAV on 31 Jan 2018 was 80, sold at 100: cost = max(50, min(80, 100)) = 80
    lot = Lot("A", 1000, date(2016, 6, 1), 50, nav_31jan2018=80)
    leg = redeem_fifo([lot], "A", 1000, date(2026, 6, 1), 100)[0]
    assert leg.cost == 80_000 and leg.gain == 20_000
    # sold at 70 (below FMV): cost = max(50, min(80, 70)) = 70 -> no gain, no loss
    leg = redeem_fifo([lot], "A", 1000, date(2026, 6, 1), 70)[0]
    assert leg.gain == 0


def test_setoff_order_and_exemption():
    # STCL 50k set off against STCG 40k first, rest 10k against LTCG 2L -> 1.9L LTCG, 1.25L exempt
    r = tax_on_gains(stcg=40_000, ltcg=200_000, stcl=50_000)
    assert r["stcg_after_setoff"] == 0 and r["ltcg_after_setoff"] == 190_000
    assert r["taxable_ltcg"] == 65_000 and r["tax"] == 8_125


def test_ltcl_cannot_offset_stcg():
    r = tax_on_gains(stcg=100_000, ltcg=0, ltcl=50_000)
    assert r["stcg_after_setoff"] == 100_000 and r["carry_forward_ltcl"] == 50_000


def test_harvest_plan_uses_exemption_and_losses():
    today = date(2026, 12, 21)
    lots = [
        Lot("Flexi Cap", 1000, date(2022, 4, 1), 50),     # LT gain at 120: 70k
        Lot("Flexi Cap", 1000, date(2023, 4, 1), 60),     # LT gain: 60k
        Lot("Small Cap", 500, date(2026, 8, 1), 200),     # ST loss at 170: -15k
    ]
    navs = {"Flexi Cap": 120, "Small Cap": 170}
    already = redeem_fifo([Lot("Index", 1000, date(2026, 2, 1), 100)], "Index", 1000, date(2026, 10, 1), 140)  # STCG 40k
    plan = harvest_plan(lots, navs, today, already)
    assert plan.tax_before == 8_000                     # 40k x 20%
    assert plan.loss_harvest[0]["fund"] == "Small Cap" and plan.loss_harvest[0]["loss"] == 15_000
    assert plan.tax_after == 5_000                      # (40k-15k) x 20%
    booked = sum(g["ltcg_booked"] for g in plan.gain_harvest)
    assert 124_000 <= booked <= 125_000                 # fills the exemption, no tax on it


def test_summarise():
    legs = redeem_fifo([Lot("A", 100, date(2024, 1, 1), 10)], "A", 100, date(2026, 1, 1), 5)
    s = summarise(legs)
    assert s["ltcl"] == 500 and s["carry_forward_ltcl"] == 500 and s["tax"] == 0


def test_ais_reconcile_flags_missed_interest_and_sales():
    r = reconcile_ais({"salary": 1_580_000, "fd_interest": 62_000, "dividends": 4_800, "securities_sale": 350_000,
                       "tds_credit": 162_500},
                      {"salary": 1_580_000, "fd_interest": 0, "dividends": 4_800, "securities_sale": 0,
                       "tds_credit": 170_000})
    items = [f["item"] for f in r["flags"]]
    assert set(items) == {"fd_interest", "securities_sale", "tds_credit"}
    assert r["risk"] == "high" and r["unreported_income"] == 62_000


def test_ais_small_gaps_ignored():
    assert reconcile_ais({"savings_interest": 10_400}, {"savings_interest": 10_000})["risk"] == "low"


def test_decode_notice():
    assert decode_notice("Communication of proposed adjustment u/s 143(1)(a) of the Income-tax Act")["section"] == "143(1)(a)"
    assert decode_notice("Intimation under section 143 (1)")["section"] == "143(1)"
    assert decode_notice("Notice u/s 139(9)")["urgency"] == "high"
    assert decode_notice("hello") is None


def test_parse_form16_sample():
    f = parse_form16(SAMPLE_FORM16)
    assert f["salary"] == 1_580_000 and f["hra_exemption"] == 144_000
    assert f["professional_tax"] == 2_400 and f["sec_80c"] == 150_000
    assert f["sec_80ccd_1b"] == 50_000 and f["sec_80d_self"] == 25_000
    assert f["tds"] == 162_500 and f["employer_regime"] == "old"


def test_direct_vs_regular():
    r = direct_vs_regular(10_000, 0, 12, 20)
    assert r["direct"] > r["regular"] and r["difference"] > 500_000
