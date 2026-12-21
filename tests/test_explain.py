from datetime import date

from itr_copilot.explain import explain_cg, explain_fund_tax, explain_regime, to_html
from itr_copilot.markets import asset_gain_tax
from itr_copilot.tax_engine import TaxProfile, compare_regimes
from itr_copilot.tools import capital_gains


def _fund(kind, buy, sell, cost, sale, **kw):
    r = asset_gain_tax(kind, buy, sell, cost=cost, sale_value=sale, **kw)
    return r, explain_fund_tax(kind, buy, sell, cost, sale, r, **kw)


def text(e):
    return " ".join(a + " " + b for a, b in e["steps"]) + " " + " ".join(e["what_changes"]) + " " + \
        " ".join(a + " " + b for a, b in e["rules"])


def test_short_term_equity_names_the_date_it_turns_long_term_and_the_saving():
    r, e = _fund("equity_fund", date(2026, 1, 15), date(2026, 11, 20), 200_000, 400_000)
    assert not r["long_term"]
    t = text(e)
    assert "short-term" in t and "16 Jan 2027" in t
    later = asset_gain_tax("equity_fund", date(2026, 1, 15), date(2027, 1, 16), cost=200_000, sale_value=400_000)
    assert f"{later['tax_with_cess']:,}"[:1].isdigit()
    assert any("saving" in c for c in e["what_changes"])
    assert "23 July 2024" in t


def test_long_term_equity_mentions_exemption_and_matches_engine_numbers():
    r, e = _fund("equity_fund", date(2023, 5, 1), date(2026, 11, 20), 300_000, 500_000)
    t = text(e)
    assert r["long_term"] and r["exempt"] == 125_000
    assert "Rs 1,25,000" in t and "Rs 75,000" in t  # exemption used and taxable gain
    assert "Rs 9,750" in t                          # 75,000 x 12.5% x 1.04


def test_debt_fund_after_2023_is_slab_whatever_holding():
    r, e = _fund("debt_fund", date(2024, 1, 1), date(2026, 6, 1), 100_000, 130_000, slab_rate_pct=20)
    t = text(e)
    assert "does not matter" in t and "50AA" in t and "slab rate (20%" in t


def test_sgb_exchange_suggests_maturity_route_and_rbi_original_is_exempt():
    _, e = _fund("sgb", date(2020, 1, 1), date(2026, 6, 1), 100_000, 200_000, sgb_mode="exchange")
    assert any("original subscriber" in c for c in e["what_changes"])
    r, e2 = _fund("sgb", date(2020, 1, 1), date(2026, 6, 1), 100_000, 200_000, sgb_mode="rbi_maturity_original")
    assert r["rate"] == "exempt" and "exempt" in text(e2)


def test_grandfathering_hint_only_when_value_missing():
    _, e = _fund("equity_fund", date(2016, 1, 1), date(2026, 6, 1), 100_000, 400_000)
    assert any("31 January 2018" in c for c in e["what_changes"])
    r, e2 = _fund("equity_fund", date(2016, 1, 1), date(2026, 6, 1), 100_000, 400_000, fmv_31jan2018=200_000)
    assert r["cost_used"] == 200_000 and not any("31 January 2018" in c for c in e2["what_changes"])


def test_loss_says_no_tax():
    r, e = _fund("equity_fund", date(2025, 1, 1), date(2025, 9, 1), 100_000, 80_000)
    assert r["tax"] == 0 and "loss" in text(e).lower()


def test_simple_capital_gains_explanations():
    cg = capital_gains("equity", date(2026, 3, 1), date(2026, 9, 1), 300_000, 500_000)
    e = explain_cg(cg, "equity", date(2026, 3, 1), date(2026, 9, 1), 300_000, 500_000)
    assert "Rs 40,000" in text(e) and any("days" in c for c in e["what_changes"])
    cg = capital_gains("equity", date(2023, 5, 1), date(2025, 10, 1), 300_000, 500_000)
    e = explain_cg(cg, "equity", date(2023, 5, 1), date(2025, 10, 1), 300_000, 500_000)
    assert "Rs 9,750" in text(e)
    cg = capital_gains("debt_mf", date(2024, 1, 1), date(2025, 10, 1), 100_000, 150_000)
    assert "50AA" in text(explain_cg(cg, "debt_mf", date(2024, 1, 1), date(2025, 10, 1), 100_000, 150_000))


def test_regime_explanation_quotes_engine_totals():
    p = TaxProfile(salary=2_400_000, sec_80c=150_000)
    cmp = compare_regimes(p)
    e = explain_regime(p, cmp)
    t = text(e)
    from itr_copilot.explain import _inr
    res = cmp[cmp["recommended"]]
    assert _inr(res["total_tax"]) in t and _inr(res["taxable_income"]) in t
    other = "old" if cmp["recommended"] == "new" else "new"
    assert _inr(cmp[other]["total_tax"]) in t


def test_regime_rebate_and_html_escaping():
    p = TaxProfile(salary=1_000_000)
    e = explain_regime(p, compare_regimes(p))
    assert "Section 87A" in text(e)
    html = to_html({"steps": [("<b>x</b>", "a & b")], "rules": [], "what_changes": []})
    assert "<b>x</b>" not in html and "&amp;" in html
