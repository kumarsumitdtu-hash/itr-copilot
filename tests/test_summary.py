from itr_copilot.summary import to_html, year_end_summary
from itr_copilot.tax_engine import TaxProfile, compare_regimes


def test_summary_numbers_match_engine():
    p = TaxProfile(salary=1_800_000, sec_80c=150_000)
    cmp = compare_regimes(p)
    s = year_end_summary(p, cmp, tds=200_000, advance_paid=0, harvest_saving=7_825)
    d = dict(s["tiles"])
    best = cmp[cmp["recommended"]]
    assert s["regime"] == cmp["recommended"]
    assert d[f"Tax, {s['regime']} regime"].replace("Rs ", "").replace(",", "") == str(best["total_tax"])
    assert "Possible saving from harvesting" in d and d["Possible saving from harvesting"] == "Rs 7,825"
    assert "Tax, " in s["text"] and "estimate" in s["text"]


def test_payable_vs_refund_label():
    p = TaxProfile(salary=1_800_000)
    cmp = compare_regimes(p)
    assert "Refund expected" in dict(year_end_summary(p, cmp, tds=cmp["new"]["total_tax"] + 5_000)["tiles"])
    assert "Still to pay" in dict(year_end_summary(p, cmp, tds=0)["tiles"])


def test_html_is_standalone_and_escaped():
    p = TaxProfile(salary=1_000_000)
    s = year_end_summary(p, compare_regimes(p), tds=0, fy_label="FY <x>")
    h = to_html(s)
    assert h.startswith("<!doctype html>") and "<x>" not in h and "&lt;x&gt;" in h
    assert "http" not in h.replace("https://", "")  # no external requests
