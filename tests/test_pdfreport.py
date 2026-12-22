import io
from datetime import date

from pypdf import PdfReader

from itr_copilot import pdfreport as pr
from itr_copilot.compliance import prefiling_check
from itr_copilot.explain import _inr, explain_cg, explain_fund_tax, explain_regime
from itr_copilot.markets import asset_gain_tax
from itr_copilot.portfolio import Lot, harvest_plan
from itr_copilot.summary import year_end_summary
from itr_copilot.taxcalendar import build_calendar
from itr_copilot.tax_engine import TaxProfile, compare_regimes
from itr_copilot.tools import capital_gains, itr_form_finder, tax_due_or_refund


def text(pdf: bytes) -> str:
    r = PdfReader(io.BytesIO(pdf))
    return " ".join(" ".join(pg.extract_text().split()) for pg in r.pages)


def is_pdf(b):
    return b[:5] == b"%PDF-" and len(b) > 1500


def test_regime_pdf_matches_engine_numbers():
    p = TaxProfile(salary=1_800_000, sec_80c=150_000)
    c = compare_regimes(p)
    due = tax_due_or_refund(p, c["recommended"], 100_000)
    b = pr.regime_pdf(p, c, due, explain_regime(p, c))
    t = text(b)
    assert is_pdf(b)
    for v in (c["old"]["total_tax"], c["new"]["total_tax"], c["savings"]):
        assert _inr(v) in t
    assert "Why this number" in t and "not tax advice" in t


def test_gains_pdfs():
    cg = capital_gains("equity", date(2023, 5, 1), date(2025, 10, 1), 300_000, 500_000)
    b = pr.gains_pdf("Capital gains tax", [("Amount invested", "Rs 3,00,000")], [("Tax (incl. 4% cess)", _inr(cg["tax_with_cess"]))],
                     explain_cg(cg, "equity", date(2023, 5, 1), date(2025, 10, 1), 300_000, 500_000), [cg["rule"]])
    assert is_pdf(b) and "Rs 9,750" in text(b)
    r = asset_gain_tax("equity_fund", date(2024, 6, 10), date(2026, 11, 20), cost=200_000, sale_value=400_000)
    e = explain_fund_tax("equity_fund", date(2024, 6, 10), date(2026, 11, 20), 200_000, 400_000, r)
    assert is_pdf(pr.gains_pdf("Tax on a sale", [("x", "y")], [("Tax", _inr(r["tax_with_cess"]))], e, [r["note"]]))


def test_harvest_pdf_with_awkward_names():
    lots = [Lot("A & B <Fund>", 100, date(2020, 1, 1), 100.0), Lot("Loss Fund", 100, date(2026, 5, 1), 200.0)]
    navs = {"A & B <Fund>": 150.0, "Loss Fund": 150.0}
    from itr_copilot.portfolio import Realised
    plan = harvest_plan(lots, navs, date(2026, 12, 22), [Realised("b", 1, date(2026, 6, 1), date(2026, 6, 1), 0, 60_000, False)])
    b = pr.harvest_pdf(lots, navs, plan, (plan.tax_before - plan.tax_after) * 1.04, 99, date(2027, 3, 31))
    t = text(b)
    assert is_pdf(b) and "A & B <Fund>" in t and "31 March 2027" in t and "Book these losses" in t


def test_prefiling_calendar_summary_itr_pdfs():
    ais = {"salary": 1_000_000, "securities_sale": 300_000, "tds_credit": 100_000}
    res = prefiling_check(ais, {"salary": 1_000_000, "tds_credit": 100_000}, {})
    assert "Readiness score" in text(pr.prefiling_pdf(res)) and "Fix these first" in text(pr.prefiling_pdf(res))
    evs = build_calendar(date(2026, 12, 22), tax_after_tds=100_000)
    assert "31 Dec 2026" in text(pr.calendar_pdf(evs))
    p = TaxProfile(salary=1_800_000)
    s = year_end_summary(p, compare_regimes(p), 100_000)
    assert "My tax year" in text(pr.summary_pdf(s))
    form = itr_form_finder(total_income=1_200_000)
    assert form["form"] in text(pr.itr_pdf(form, [("Total income", "Rs 12,00,000")]))


def test_long_content_paginates():
    rows = [(f"Row {i}", "x" * 40) for i in range(200)]
    b = pr.build_pdf("Long", "sub", [("kv", rows)])
    assert len(PdfReader(io.BytesIO(b)).pages) > 1
