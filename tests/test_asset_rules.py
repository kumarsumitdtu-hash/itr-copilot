"""Every asset type x purchase-date x sale-date regime x sub-option in the fund-type tool."""
from datetime import date

import pytest

from itr_copilot.markets import ASSETS, SGB_MODES, asset_gain_tax, classify

D = date
LT, ST, SLAB = "Long-term (LTCG)", "Short-term (STCG)", "Slab rate, any holding period"


def t(asset, buy, sell, cost=100_000, sale=300_000, **kw):
    kw.setdefault("ltcg_exemption_left", 0)
    return asset_gain_tax(asset, buy, sell, cost=cost, sale_value=sale, slab_rate_pct=30, **kw)


# (asset, buy, sell, kwargs, expected type, expected rate label, expected tax before cess)
CASES = [
    # Listed shares and equity funds: 12 months, 20% / 12.5% from 23 Jul 2024, 15% / 10% before
    ("equity_share", D(2025, 1, 10), D(2026, 1, 10), {}, ST, "20%", 40_000),
    ("equity_share", D(2025, 1, 10), D(2026, 1, 11), {}, LT, "12.5%", 25_000),
    ("equity_share", D(2023, 1, 10), D(2023, 12, 1), {}, ST, "15%", 30_000),
    ("equity_share", D(2022, 1, 10), D(2024, 5, 1), {}, LT, "10%", 20_000),
    ("equity_fund", D(2025, 1, 10), D(2026, 1, 11), {}, LT, "12.5%", 25_000),
    ("equity_fund", D(2025, 9, 1), D(2026, 3, 1), {}, ST, "20%", 40_000),
    ("equity_fof", D(2025, 1, 10), D(2026, 1, 11), {}, LT, "12.5%", 25_000),
    ("reit_invit", D(2025, 1, 10), D(2026, 1, 11), {}, LT, "12.5%", 25_000),
    ("reit_invit", D(2021, 1, 10), D(2023, 6, 1), {}, ST, "15%", 30_000),  # 36 months before Jul 2024
    # Debt funds
    ("debt_fund", D(2023, 5, 1), D(2026, 6, 1), {}, SLAB, "slab (30%)", 60_000),
    ("debt_fund", D(2023, 5, 1), D(2023, 9, 1), {}, SLAB, "slab (30%)", 60_000),
    ("debt_fund", D(2022, 5, 1), D(2024, 8, 1), {}, LT, "12.5%", 25_000),      # 27 months > 24
    ("debt_fund", D(2022, 9, 1), D(2024, 8, 1), {}, ST, "slab (30%)", 60_000),  # 23 months
    ("debt_fund", D(2020, 5, 1), D(2024, 5, 1), {}, LT, "20% with indexation", None),
    ("debt_fund", D(2022, 5, 1), D(2024, 5, 1), {}, ST, "slab (30%)", 60_000),  # 24 months < 36 before Jul 2024
    # Gold / international fund of funds (unlisted)
    ("gold_intl_fund", D(2023, 6, 1), D(2025, 3, 1), {}, SLAB, "slab (30%)", 60_000),   # specified fund
    ("gold_intl_fund", D(2023, 6, 1), D(2025, 7, 1), {}, LT, "12.5%", 25_000),         # 25 months, after Apr 2025
    ("gold_intl_fund", D(2024, 6, 1), D(2025, 7, 1), {}, ST, "slab (30%)", 60_000),
    ("gold_intl_fund", D(2021, 6, 1), D(2024, 8, 1), {}, LT, "12.5%", 25_000),
    ("gold_intl_fund", D(2020, 6, 1), D(2024, 6, 1), {}, LT, "20% with indexation", None),
    # Hybrid 35-65% equity: never specified
    ("hybrid_fund", D(2023, 6, 1), D(2025, 7, 1), {}, LT, "12.5%", 25_000),
    ("hybrid_fund", D(2023, 6, 1), D(2025, 3, 1), {}, ST, "slab (30%)", 60_000),
    ("hybrid_fund", D(2020, 6, 1), D(2024, 6, 1), {}, LT, "20% with indexation", None),
    # Gold / silver / international ETF (listed)
    ("listed_etf_other", D(2023, 6, 1), D(2025, 3, 1), {}, SLAB, "slab (30%)", 60_000),
    ("listed_etf_other", D(2024, 1, 1), D(2025, 6, 1), {}, LT, "12.5%", 25_000),
    ("listed_etf_other", D(2025, 1, 1), D(2025, 12, 1), {}, ST, "slab (30%)", 60_000),
    ("listed_etf_other", D(2020, 6, 1), D(2024, 6, 1), {}, LT, "20% with indexation", None),
    # SGB
    ("sgb", D(2018, 1, 1), D(2026, 1, 1), {"sgb_mode": "exchange"}, LT, "12.5%", 25_000),
    ("sgb", D(2025, 1, 1), D(2025, 12, 1), {"sgb_mode": "exchange"}, ST, "slab (30%)", 60_000),
    ("sgb", D(2018, 1, 1), D(2026, 6, 1), {"sgb_mode": "rbi_maturity_original"}, "Exempt", "exempt", 0),
    ("sgb", D(2020, 1, 1), D(2026, 6, 1), {"sgb_mode": "rbi_maturity_secondary"}, LT, "12.5%", 25_000),
    ("sgb", D(2020, 1, 1), D(2026, 1, 1), {"sgb_mode": "rbi_maturity_secondary"}, "Exempt", "exempt", 0),
    ("sgb", D(2019, 1, 1), D(2026, 6, 1), {"sgb_mode": "rbi_early"}, LT, "12.5%", 25_000),
    ("sgb", D(2019, 1, 1), D(2025, 6, 1), {"sgb_mode": "rbi_early"}, "Exempt", "exempt", 0),
    # Bonds
    ("listed_bond", D(2024, 1, 1), D(2025, 6, 1), {}, LT, "12.5%", 25_000),
    ("listed_bond", D(2025, 1, 1), D(2025, 12, 1), {}, ST, "slab (30%)", 60_000),
    ("listed_bond", D(2021, 1, 1), D(2024, 6, 1), {}, LT, "10%", 20_000),
    ("unlisted_bond", D(2020, 1, 1), D(2026, 1, 1), {}, SLAB, "slab (30%)", 60_000),
    ("unlisted_bond", D(2020, 1, 1), D(2024, 6, 1), {}, LT, "20%", 40_000),
    # Foreign and unlisted shares
    ("foreign_share", D(2024, 1, 1), D(2026, 1, 2), {}, LT, "12.5%", 25_000),
    ("foreign_share", D(2024, 1, 1), D(2025, 12, 1), {}, ST, "slab (30%)", 60_000),
    ("foreign_share", D(2020, 1, 1), D(2024, 6, 1), {}, LT, "20% with indexation", None),
    ("unlisted_share", D(2022, 1, 1), D(2024, 8, 1), {}, LT, "12.5%", 25_000),
    ("unlisted_share", D(2022, 1, 1), D(2024, 6, 1), {}, ST, "slab (30%)", 60_000),
]


@pytest.mark.parametrize("asset,buy,sell,kw,typ,rate,tax", CASES)
def test_rule_matrix(asset, buy, sell, kw, typ, rate, tax):
    r = t(asset, buy, sell, **kw)
    assert r["type"] == typ
    assert r["rate"] == rate
    if tax is not None:
        assert r["tax"] == tax
        assert r["tax_with_cess"] == round(tax * 1.04)


def test_every_asset_and_sgb_mode_covered():
    assert {c[0] for c in CASES} == set(ASSETS)
    assert {c[3].get("sgb_mode") for c in CASES if c[0] == "sgb"} == set(SGB_MODES)


def test_indexation_uses_cii():
    # Debt fund bought FY 2020-21 (CII 301), sold FY 2024-25 (CII 363) before 23 Jul 2024
    r = t("debt_fund", D(2020, 5, 1), D(2024, 5, 1), cost=100_000, sale=150_000)
    idx = 100_000 * 363 / 301
    assert r["cost_used"] == round(idx)
    assert r["tax"] == round((150_000 - idx) * 0.20)


def test_sgb_before_jul_2024_takes_lower_of_10_and_20_indexed():
    r = t("sgb", D(2016, 8, 1), D(2024, 5, 1), cost=100_000, sale=200_000, sgb_mode="exchange")
    without = 100_000 * 0.10
    indexed = (200_000 - 100_000 * 363 / 264) * 0.20
    assert r["tax"] == round(min(without, indexed))


def test_grandfathering_cost_step_up():
    # Bought 2017 for 1 lakh, worth 2.5 lakh on 31 Jan 2018, sold for 3 lakh
    r = t("equity_fund", D(2017, 6, 1), D(2025, 6, 1), fmv_31jan2018=250_000)
    assert r["cost_used"] == 250_000 and r["tax"] == round(50_000 * 0.125)
    # FMV above sale value: cost capped at sale value, so no gain
    r = t("equity_share", D(2017, 6, 1), D(2025, 6, 1), cost=100_000, sale=200_000, fmv_31jan2018=260_000)
    assert r["cost_used"] == 200_000 and r["tax"] == 0
    # Grandfathering does not apply to purchases after 31 Jan 2018
    assert t("equity_fund", D(2018, 2, 1), D(2025, 6, 1), fmv_31jan2018=250_000)["cost_used"] == 100_000


def test_equity_exemption_only_for_equity_long_term():
    lt = asset_gain_tax("equity_fund", D(2024, 1, 1), D(2025, 6, 1), cost=100_000, sale_value=300_000)
    assert lt["exempt"] == 125_000 and lt["tax"] == round(75_000 * 0.125)
    part = asset_gain_tax("equity_fund", D(2024, 1, 1), D(2025, 6, 1), cost=100_000, sale_value=300_000,
                          ltcg_exemption_left=25_000)
    assert part["exempt"] == 25_000
    old = asset_gain_tax("equity_share", D(2022, 1, 1), D(2023, 6, 1), cost=100_000, sale_value=300_000)
    assert old["exempt"] == 100_000  # Rs 1 lakh before FY 2024-25
    for a in ("foreign_share", "listed_etf_other", "hybrid_fund", "sgb"):
        assert asset_gain_tax(a, D(2020, 1, 1), D(2026, 6, 1), cost=100_000, sale_value=300_000)["exempt"] == 0


def test_notes_match_the_option():
    ex = t("sgb", D(2018, 1, 1), D(2026, 1, 1), sgb_mode="exchange")["note"]
    assert "exempt" not in ex.lower().split("2.5%")[0]
    assert "exempt" in t("sgb", D(2018, 1, 1), D(2026, 6, 1), sgb_mode="rbi_maturity_original")["note"]
    assert "50AA" in t("debt_fund", D(2023, 5, 1), D(2026, 6, 1))["note"]
    assert "24 months" in t("debt_fund", D(2022, 5, 1), D(2024, 8, 1))["note"]
    assert "specified" in t("gold_intl_fund", D(2023, 6, 1), D(2025, 3, 1))["note"]


def test_losses():
    r = t("equity_share", D(2025, 1, 1), D(2026, 6, 1), cost=300_000, sale=200_000)
    assert r["type"] == "Long-term loss" and r["tax"] == 0
    assert t("debt_fund", D(2023, 5, 1), D(2026, 6, 1), cost=300_000, sale=200_000)["type"] == "Loss"


def test_classify_rejects_unknown():
    with pytest.raises(ValueError):
        classify("crypto", D(2024, 1, 1), D(2025, 1, 1))
    with pytest.raises(ValueError):
        asset_gain_tax("equity_share", D(2025, 1, 1), D(2024, 1, 1), 1_000)
