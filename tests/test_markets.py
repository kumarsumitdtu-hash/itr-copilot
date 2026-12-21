from datetime import date

from itr_copilot.markets import (apply_bonus, apply_split, asset_gain_tax, buyback_tax, dividend_tax, fo_turnover,
                                 rsu_sale, ShareLot, trade_charges, trader_tax)


def test_equity_fund_long_term_after_12_months():
    r = asset_gain_tax("equity_fund", date(2025, 1, 10), date(2026, 1, 11), 200_000)
    assert r["type"] == "Long-term (LTCG)" and r["exempt"] == 125_000 and r["tax"] == 9_375
    assert asset_gain_tax("equity_fund", date(2025, 1, 10), date(2026, 1, 10), 100_000)["type"] == "Short-term (STCG)"


def test_new_debt_fund_always_slab():
    r = asset_gain_tax("debt_fund_new", date(2023, 5, 1), date(2026, 6, 1), 100_000, slab_rate_pct=20)
    assert r["type"] == "Slab rate, any holding period" and r["tax"] == 20_000


def test_old_debt_fund_24_months():
    r = asset_gain_tax("debt_fund_old", date(2022, 5, 1), date(2025, 6, 1), 100_000)
    assert r["type"] == "Long-term (LTCG)" and r["tax"] == 12_500


def test_gold_fof_vs_gold_etf_holding_period():
    buy, sell = date(2025, 1, 1), date(2026, 6, 1)  # 17 months
    assert asset_gain_tax("other_fund", buy, sell, 50_000)["type"] == "Short-term (STCG)"
    assert asset_gain_tax("listed_etf_other", buy, sell, 50_000)["type"] == "Long-term (LTCG)"


def test_sgb_original_subscriber_exempt():
    assert asset_gain_tax("sgb", date(2018, 1, 1), date(2026, 1, 1), 300_000, original_sgb_redemption=True)["tax"] == 0


def test_unlisted_bond_slab():
    assert asset_gain_tax("unlisted_bond", date(2020, 1, 1), date(2026, 1, 1), 10_000, 10)["tax"] == 1_000


def test_fo_turnover_absolute_sum():
    assert fo_turnover([5_000, -3_000, 2_000, -10_000]) == 20_000


def test_trader_fo_loss_not_against_salary():
    r = trader_tax(salary=1_500_000, fo_pnl=-200_000, fo_turnover_amt=2_000_000, other_income=50_000)
    assert r["carry_forward_business_loss"] == 150_000      # only the 50k other income absorbs it
    assert r["total_tax"] == 97_500                          # salary tax unchanged
    assert r["itr_form"] == "ITR-3" and not r["tax_audit"]


def test_trader_spec_loss_separate_and_fo_profit_taxed():
    r = trader_tax(salary=1_000_000, intraday_pnl=-40_000, fo_pnl=300_000, fo_expenses=20_000,
                   fo_turnover_amt=3_000_000)
    assert r["carry_forward_speculative_loss"] == 40_000
    assert r["non_speculative_income"] == 280_000
    assert r["taxable_income"] == 1_000_000 - 75_000 + 280_000


def test_trader_audit_rules():
    assert trader_tax(fo_pnl=500_000, fo_turnover_amt=120_000_000)["tax_audit"]
    r = trader_tax(salary=1_000_000, fo_pnl=10_000, fo_turnover_amt=5_000_000, used_44ad_in_last_5_years=True)
    assert r["tax_audit"]
    assert not trader_tax(salary=1_000_000, fo_pnl=10_000, fo_turnover_amt=5_000_000)["tax_audit"]


def test_trade_charges_options_stt_on_sell_premium():
    r = trade_charges("options", buy_value=10_000, sell_value=12_000)
    assert r["stt"] == 18.0               # 0.15% of 12,000 sell premium
    assert r["net_pnl"] < r["gross_pnl"]


def test_trade_charges_delivery():
    r = trade_charges("delivery", 100_000, 110_000, brokerage_per_order=0)
    assert r["stt"] == 210.0 and r["stamp_duty"] == 15.0


def test_split_and_bonus():
    lot = ShareLot("ABC", 100, date(2020, 1, 1), 100_000)
    s = apply_split(lot, 5)
    assert s.qty == 500 and s.cost == 100_000 and s.buy_date == lot.buy_date
    orig, bonus = apply_bonus(lot, 1, 1, date(2025, 6, 1))
    assert bonus.qty == 100 and bonus.cost == 0 and bonus.buy_date == date(2025, 6, 1)


def test_buyback_regimes():
    new = buyback_tax(date(2026, 6, 1), 100, 1_500, 100_000, buy_date=date(2020, 1, 1))
    assert new["treatment"].startswith("capital gains") and new["gain"] == 50_000 and new["tax"] == 0
    old = buyback_tax(date(2025, 6, 1), 100, 1_500, 100_000, slab_rate_pct=30)
    assert old["dividend"] == 150_000 and old["capital_loss_created"] == 100_000


def test_rsu_sale():
    r = rsu_sale(date(2023, 3, 15), date(2026, 6, 1), 10, 100, 150, 82, 86)
    assert r["perquisite_at_vest"] == 82_000 and r["sale_value"] == 129_000
    assert r["type"] == "Long-term (LTCG)" and r["tax"] == round(47_000 * 0.125)


def test_dividend_tds_threshold():
    r = dividend_tax({"ITC": 12_000, "Infosys": 8_000}, slab_rate_pct=30)
    assert r["tds_deducted"] == 1_200 and r["payers_with_tds"] == ["ITC"]
