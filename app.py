"""Streamlit app: regime calculator and tax assistant for users.

Users see only the calculator and the assistant. The product team's views
(eval scorecard, funnel dashboard, A/B readout, debug details) are hidden
unless team mode is on:

    streamlit run app.py                      # what users see
    ITR_COPILOT_TEAM=1 streamlit run app.py   # team mode
    (or open the app with ?team=1)
"""

import html
import os
import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

from itr_copilot.assistant import get_assistant, inr
from datetime import date

from itr_copilot.cas import CasError, read_cas
from itr_copilot.compliance import AIS_ITEMS, CHECKLIST, NOTICES, prefiling_check, SAMPLE_FORM16, decode_notice, parse_form16, reconcile_ais
from itr_copilot.explain import explain_cg, explain_fund_tax, explain_regime, to_html as why_html
from itr_copilot.investments import direct_vs_regular, sip_future_value
from itr_copilot.fundtype import guess_fund_type, is_equity
from itr_copilot.markets import (ASSETS, SGB_MODES, classify, CHARGE_RATES, ShareLot, apply_bonus, apply_split, asset_gain_tax,
                                 buyback_tax, dividend_tax, rsu_sale, trade_charges, trader_tax)
from itr_copilot.portfolio import Lot, Realised, harvest_plan, summarise
from itr_copilot.statements import SAMPLE_STATEMENT, parse_statement, set_fund_types, summarise_result
from itr_copilot.tax_engine import FY, TaxProfile, compare_regimes, hra_exemption
import ui_charts as uc
from itr_copilot.tools import (CG_ASSETS, capital_gains, itr_form_finder, late_filing_check, tax_due_or_refund,
                               tax_saving_plan)

from itr_copilot.i18n import LANGUAGES, tr
from itr_copilot import pdfreport as pr
from itr_copilot.privacy import redact
from itr_copilot.summary import year_end_summary
from itr_copilot.taxcalendar import build_calendar, next_up, to_ics
from itr_copilot.quality import load_report, summarise_eval, ticket_stats

ROOT = Path(__file__).parent
TEAM = os.environ.get("ITR_COPILOT_TEAM") == "1" or st.query_params.get("team") == "1"

st.set_page_config(page_title="ITR Copilot", page_icon=":material/receipt_long:", layout="wide")

PAGES = {
    # key: (group, title, icon, url path)
    "page_calc": ("Filing", "Regime and refund", ":material/calculate:", "regime"),
    "page_save": ("Filing", "Save more tax", ":material/savings:", "save-tax"),
    "page_itr": ("Filing", "Which ITR form?", ":material/description:", "itr-form"),
    "page_late": ("Filing", "Deadlines and late fees", ":material/event:", "late-filing"),
    "page_calendar": ("Filing", "Tax calendar", ":material/calendar_month:", "tax-calendar"),
    "page_ais": ("Filing", "Pre-filing check", ":material/fact_check:", "pre-filing-check"),
    "page_cg": ("Mutual funds", "Capital gains", ":material/trending_up:", "capital-gains"),
    "page_fund": ("Mutual funds", "Tax by fund type", ":material/category:", "fund-type"),
    "page_harvest": ("Mutual funds", "MF tax harvesting", ":material/agriculture:", "harvesting"),
    "page_sip": ("Mutual funds", "SIP planner", ":material/show_chart:", "sip"),
    "page_trader": ("Stocks and trading", "Trader tax (F&O, intraday)", ":material/candlestick_chart:", "trader-tax"),
    "page_charges": ("Stocks and trading", "Trade charges", ":material/receipt:", "trade-charges"),
    "page_stocks": ("Stocks and trading", "Stocks, RSUs and dividends", ":material/account_balance:", "stocks"),
    "page_summary": ("After filing", "Year-end summary", ":material/summarize:", "year-end-summary"),
    "page_notice": ("After filing", "Notice help", ":material/mail:", "notices"),
    "page_chat": ("Ask", "Ask a tax question", ":material/chat:", "ask"),
    "page_privacy": ("About", "Privacy and trust", ":material/lock:", "privacy"),
    "page_evals": ("Team only", "AI quality dashboard", ":material/rule:", "evals"),
    "page_funnel": ("Team only", "Funnel dashboard", ":material/filter_alt:", "funnel"),
}

st.html("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Sans+Devanagari:wght@400;500;600;700&family=Noto+Sans+Telugu:wght@400;500;600;700&display=swap');
:root { --ink:#0f172a; --muted:#64748b; --line:#e2e8f0; --brand:#0f766e; --brand-soft:#ccfbf1; --mint:#b8f5d0; }
html, body, .stApp, button, input, textarea, select, [data-testid="stMarkdownContainer"] { font-family: 'Inter', 'Noto Sans Devanagari', 'Noto Sans Telugu', system-ui, -apple-system, 'Segoe UI', sans-serif !important; }
.stApp { background: linear-gradient(180deg, #f0fdf9 0px, #ffffff 260px); }
header[data-testid="stHeader"] { background: transparent; }
#MainMenu, footer, [data-testid="stDecoration"], [data-testid="stToolbarActions"], [data-testid="stMainMenu"] { visibility: hidden; height: 0; }
.block-container { max-width: 1100px; padding-top: 2rem; padding-bottom: 4rem; }
section[data-testid="stSidebar"] { background: #f8fafc; border-right: 1px solid var(--line); }
[data-testid="stSidebarNav"] a { border-radius: 10px; }
[data-testid="stSidebarNav"] a[aria-current="page"] { background: var(--brand-soft) !important; }
[data-testid="stSidebarNav"] a[aria-current="page"] span { color: var(--brand) !important; font-weight: 600; }
[data-testid="stSidebarNav"] a span { font-size: 0.92rem; color: #334155; }
[data-testid="stNavSectionHeader"] { color: var(--muted) !important; font-size: 0.72rem !important; letter-spacing: 0.08em; text-transform: uppercase; font-weight: 600; }
[data-testid="stLogo"] { height: 2.4rem; max-width: 100%; }
.hero { display: flex; justify-content: space-between; align-items: center; gap: 16px; overflow: hidden; border: 1px solid var(--line); border-radius: 18px; padding: 22px 26px; margin-bottom: 8px;
        background: linear-gradient(120deg, #ffffff 0%, #ffffff 55%, var(--tint) 100%); box-shadow: 0 1px 2px rgba(15,23,42,.04); }
.eyebrow { display: inline-block; font-size: 0.7rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase;
           color: var(--fg); background: var(--tint); padding: 4px 11px; border-radius: 999px; }
.page-title { padding: 0; font-size: 1.9rem; font-weight: 700; letter-spacing: -0.02em; color: var(--ink); margin: 10px 0 2px; line-height: 1.2; }
.page-sub { color: var(--muted); font-size: 0.95rem; margin: 0; }
.hero-art { flex: 0 0 auto; opacity: .95; }
@media (max-width: 640px) { .hero-art { display: none; } }
[data-testid="stVegaLiteChart"], [data-testid="stGraphVizChart"] { background: #fff; border: 1px solid var(--line); border-radius: 14px; padding: 10px 12px; }
h2, h3 { letter-spacing: -0.01em; font-weight: 650 !important; color: var(--ink); }
div[data-testid="stMetric"] { background: #fff; border: 1px solid var(--line); border-left: 4px solid var(--brand);
           border-radius: 14px; padding: 14px 18px; box-shadow: 0 1px 2px rgba(15,23,42,.04); }
div[data-testid="stMetricLabel"] p { color: var(--muted) !important; font-size: 0.8rem !important; font-weight: 500; }
div[data-testid="stMetricValue"] { font-size: 1.55rem !important; font-weight: 700; letter-spacing: -0.01em; color: var(--ink); }
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button { background: var(--brand); color: #fff; border: 1px solid var(--brand);
           border-radius: 10px; padding: 0.45rem 1.15rem; font-weight: 600; }
.stButton > button:hover, .stFormSubmitButton > button:hover { background: #115e59; color: #fff; border-color: #115e59; }
div[data-baseweb="input"], div[data-baseweb="select"] > div, div[data-baseweb="textarea"] { border-radius: 10px !important; }
[data-testid="stExpander"] details { border: 1px solid var(--line) !important; border-radius: 12px !important; background: #fff; }
div[data-testid="stAlert"] { border-radius: 12px; }
[data-testid="stTable"] table { border-radius: 12px; overflow: hidden; }
/* Input tiles: label on top, big value, no steppers */
[data-testid="stNumberInput"], [data-testid="stTextInput"], [data-testid="stDateInput"], [data-testid="stSelectbox"] {
  background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 10px 14px 8px;
  transition: border-color .15s, box-shadow .15s; }
[data-testid="stNumberInput"]:focus-within, [data-testid="stTextInput"]:focus-within,
[data-testid="stDateInput"]:focus-within, [data-testid="stSelectbox"]:focus-within {
  border-color: var(--brand); box-shadow: 0 0 0 3px rgba(15,118,110,.12); }
[data-testid="stNumberInput"] [data-testid="stWidgetLabel"] p, [data-testid="stTextInput"] [data-testid="stWidgetLabel"] p,
[data-testid="stDateInput"] [data-testid="stWidgetLabel"] p, [data-testid="stSelectbox"] [data-testid="stWidgetLabel"] p {
  color: var(--muted) !important; font-size: 0.78rem !important; font-weight: 500; }
[data-testid="stNumberInput"] [data-testid="stWidgetLabel"], [data-testid="stTextInput"] [data-testid="stWidgetLabel"],
[data-testid="stDateInput"] [data-testid="stWidgetLabel"], [data-testid="stSelectbox"] [data-testid="stWidgetLabel"] { min-height: 0; margin-bottom: 0; }
[data-testid="stNumberInputStepUp"], [data-testid="stNumberInputStepDown"] { display: none !important; }
[data-testid="stNumberInput"] div[data-baseweb="input"], [data-testid="stTextInput"] div[data-baseweb="input"],
[data-testid="stDateInput"] div[data-baseweb="input"], [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
  background: transparent !important; border: none !important; box-shadow: none !important; padding-left: 0 !important; }
[data-testid="stNumberInput"] input, [data-testid="stTextInput"] input, [data-testid="stDateInput"] input {
  font-size: 1.08rem !important; font-weight: 700 !important; color: var(--ink) !important; padding-left: 0 !important;
  background: transparent !important; }
[data-testid="stSelectbox"] div[data-baseweb="select"] div { font-weight: 650; color: var(--ink); }
[data-testid="stNumberInputContainer"], [data-testid="stDateInputField"], [data-testid="stTextInput"] div:has(> input),
[data-testid="stSelectbox"] div:has(> input), [data-testid="stTextInputRootElement"] {
  background: transparent !important; border-color: transparent !important; box-shadow: none !important;
  padding-left: 0 !important; min-height: 0 !important; }
.f16-card { border: 1px solid #99f6e4; background: #f0fdfa; border-radius: 14px; padding: 16px 18px; margin-top: 6px; }
.f16-head { color: #0f766e; font-weight: 600; font-size: 0.92rem; margin-bottom: 12px; }
.f16-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 10px; }
.f16-item { background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 10px 12px; display: flex; flex-direction: column; gap: 2px; }
.f16-item span { color: #64748b; font-size: 0.78rem; }
.f16-item b { color: #0f172a; font-size: 1.05rem; }
.f16-note { color: #475569; font-size: 0.85rem; margin-top: 12px; }
.f16-note:empty { display: none; }
.cal { list-style: none; padding: 0; margin: 8px 0 12px; display: flex; flex-direction: column; gap: 8px; }
.cal-row { display: flex; gap: 14px; border: 1px solid var(--line); border-radius: 14px; padding: 12px 14px; background: #fff; }
.cal-row.past { opacity: .6; } .cal-row.soon { border-color: #f59e0b; background: #fffbeb; } .cal-row.today { border-color: #e11d48; background: #fff1f2; }
.cal-date { min-width: 58px; text-align: center; display: flex; flex-direction: column; border-right: 1px solid var(--line); padding-right: 12px; }
.cal-date b { font-size: 1.4rem; line-height: 1.1; } .cal-date span { color: #475569; font-size: .72rem; }
.cal-body { flex: 1; } .cal-top { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; align-items: baseline; }
.cal-body p { margin: 4px 0 0; color: #475569; font-size: .88rem; line-height: 1.5; }
.pill { font-size: .72rem; font-weight: 700; padding: 2px 10px; border-radius: 999px; background: #e2e8f0; color: #334155; }
.pill.soon { background: #fde68a; color: #92400e; } .pill.today { background: #fecdd3; color: #9f1239; } .pill.later { background: #ccfbf1; color: #0f766e; }
.gate { display: flex; flex-wrap: wrap; gap: 6px 16px; align-items: baseline; border-radius: 12px; padding: 12px 18px; margin: 10px 0 8px; }
.gate b { font-size: 1.05rem; } .gate span { font-size: .88rem; }
.gate.pass { background: #ccfbf1; color: #0f766e; } .gate.fail { background: #ffe4e6; color: #be123c; }
.trust { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; margin-bottom: 10px; }
.trust-row { border: 1px solid var(--line); border-radius: 14px; padding: 14px 16px; background: #fff; display: flex; flex-direction: column; gap: 6px; }
.trust-row b { font-size: .95rem; }
.trust-row p { margin: 0; color: #475569; font-size: .86rem; line-height: 1.5; flex: 1; }
.trust-row span { align-self: flex-start; font-size: .72rem; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; padding: 3px 10px; border-radius: 999px; }
.trust-row.stay span { background: #ccfbf1; color: #0f766e; }
.trust-row.leaves span { background: #fef3c7; color: #b45309; }
[data-testid="stCheckbox"] label p, [data-testid="stCheckbox"] [data-testid="stWidgetLabel"] p { white-space: normal !important; overflow: visible !important; text-overflow: clip !important; }
.issues { display: flex; flex-direction: column; gap: 10px; margin: 6px 0 10px; }
.issue { border: 1px solid var(--line); border-left: 4px solid #f59e0b; border-radius: 12px; background: #fff; padding: 12px 16px; }
.issue.high { border-left-color: #e11d48; }
.issue-top { display: flex; justify-content: space-between; gap: 12px; align-items: baseline; }
.issue-top span { color: #0f766e; font-weight: 600; font-size: .82rem; white-space: nowrap; }
.issue p { margin: 4px 0 0; color: #475569; font-size: .9rem; line-height: 1.5; }
.issue p.fix { color: #0f172a; }
.issue p.fix::before { content: "Fix: "; font-weight: 600; color: #0f766e; }
.why { color: #0f172a; font-size: 0.92rem; }
.why-steps { list-style: none; counter-reset: s; padding: 0; margin: 4px 0 12px; display: flex; flex-direction: column; gap: 8px; }
.why-steps li { counter-increment: s; display: grid; grid-template-columns: 28px 1fr; column-gap: 10px; align-items: start; }
.why-steps li::before { content: counter(s); grid-row: 1 / span 2; width: 24px; height: 24px; border-radius: 50%; background: var(--brand-soft); color: var(--brand); font-weight: 700; font-size: .78rem; display: flex; align-items: center; justify-content: center; }
.why-steps b { font-weight: 600; }
.why-steps span { color: #475569; line-height: 1.5; }
.why-box { border: 1px solid var(--line); border-radius: 12px; padding: 10px 14px; margin-top: 8px; background: #f8fafc; }
.why-box.rules { background: #fff; }
.why-h { font-size: .72rem; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); margin-bottom: 4px; }
.why-box ul { margin: 0; padding-left: 18px; color: #334155; line-height: 1.55; }
.why-box em { color: #64748b; font-style: normal; font-size: .85em; display: block; }
.save-banner { display: flex; align-items: center; gap: 22px; flex-wrap: wrap; border-radius: 16px; padding: 16px 22px; margin: 10px 0 14px;
               background: linear-gradient(120deg, #115e59 0%, #0f766e 100%); color: #fff; }
.save-banner div { display: flex; flex-direction: column; }
.save-banner span { font-size: 0.8rem; opacity: .9; }
.save-banner b { font-size: 2rem; line-height: 1.1; }
.save-banner p { margin: 0; flex: 1 1 260px; font-size: 0.9rem; opacity: .95; color: #fff; }
.save-banner.none { background: #f1f5f9; color: #334155; }
.save-banner.none p, .save-banner.none span { color: #334155; }
.save-banner.none span { font-size: 1rem; font-weight: 600; opacity: 1; }
:focus-visible { outline: 3px solid #0f766e !important; outline-offset: 2px; border-radius: 6px; }
.stButton button, .stDownloadButton button, [data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"] { min-height: 44px; }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; scroll-behavior: auto !important; } }
.disclaimer { color: #64748b; font-size: 0.78rem; margin-top: 2.5rem; border-top: 1px solid #f1f5f9; padding-top: 0.8rem; }
</style>
""")


SUBS = {
    "page_calc": "Old vs new regime, refund and HRA, in one place.",
    "page_save": "What each unused deduction would save you.",
    "page_itr": "Answer a few questions; the form is picked for you.",
    "page_late": "What missing the deadline costs, and what you can still do.",
    "page_cg": "Short- or long-term, and the tax on it.",
    "page_fund": "Rules by fund type, purchase date and sale date.",
    "page_harvest": "Book losses and tax-free gains before 31 March.",
    "page_sip": "What a monthly SIP could grow to.",
    "page_trader": "Intraday, F&O and delivery trades, taxed together.",
    "page_charges": "Everything a trade really costs.",
    "page_stocks": "Buybacks, bonus and split, US RSUs and dividends.",
    "page_ais": "Catch mismatches before the tax department does, and see how ready your return is.",
    "page_notice": "What your notice means and what to do next.",
    "page_chat": "Plain-English answers, with the rules they rely on.",
    "page_privacy": "What happens to what you type, in plain words.",
    "page_calendar": "Every date that matters this year, with the amount due.",
    "page_summary": "Your tax year on one card you can save or share.",
    "page_evals": "Does the assistant clear the launch bar, and where does it fail.",
    "page_funnel": "Where filers drop off (simulated season).",
}

# Fund types a mutual fund statement can hold (keys of markets.ASSETS).
FUND_TYPES = ["equity_fund", "debt_fund", "hybrid_fund", "gold_intl_fund", "listed_etf_other", "equity_share"]
GROUP_COLORS = {  # tint, text
    "Filing": ("#ccfbf1", "#0f766e"), "Mutual funds": ("#dcfce7", "#15803d"),
    "Stocks and trading": ("#e0e7ff", "#4338ca"), "After filing": ("#fef3c7", "#b45309"),
    "Ask": ("#f3e8ff", "#7e22ce"), "About": ("#ccfbf1", "#0f766e"), "Team only": ("#f1f5f9", "#334155"),
}


def t(text: str, **kw) -> str:
    """Text in the language chosen in the sidebar (English if no translation exists)."""
    return tr(text, st.session_state.get("lang", "en"), **kw)


def why_panel(expl: dict, label: str = "Why this number?") -> None:
    """Collapsed explanation under a result: steps, what would change it, rule and effective date."""
    with st.expander(label, icon=":material/help:"):
        st.html(why_html(expl))


def pdf_button(data: bytes, filename: str, key: str) -> None:
    """A 'Download PDF' button for the result above it."""
    st.download_button(t("Download PDF"), data, filename, "application/pdf", icon=":material/picture_as_pdf:", key=key,
                       help=t("The PDF is in English."))


def page_head(key: str) -> None:
    group, title, _, _ = PAGES[key]
    tint, fg = GROUP_COLORS[group]
    st.html(f'<div class="hero" style="--tint:{tint};--fg:{fg}"><div><span class="eyebrow">{t(group)}</span>'
            f'<h1 class="page-title">{t(title)}</h1><p class="page-sub">{t(SUBS.get(key, ""))}</p></div>'
            f'{uc.art(group, fg)}</div>')


st.logo(str(ROOT / "assets" / "logo.svg"), size="large")


def _num(box, label, lo, hi, default, key, **kw):
    """number_input with a stable key, so the value survives a language switch and Form 16 can fill it."""
    # Streamlit forgets a widget when its page isn't showing, so keep a copy for when the user returns.
    if key not in st.session_state:
        st.session_state[key] = st.session_state.get("kept", {}).get(key, default)
    value = box.number_input(t(label), lo, hi, key=key, **kw)
    st.session_state.setdefault("kept", {})[key] = value
    return value


FORM16_MAX = {"c_hra": 2_000_000, "c_80c": 500_000, "c_80d": 100_000, "c_nps": 100_000, "c_pt": 2_500}


def _fill_from_form16():
    found = parse_form16(st.session_state.get("f16_text", SAMPLE_FORM16))
    st.session_state["f16"] = found
    for k, f in (("c_salary", "salary"), ("c_hra", "hra_exemption"), ("c_80c", "sec_80c"), ("c_80d", "sec_80d_self"),
                 ("c_nps", "sec_80ccd_1b"), ("c_pt", "professional_tax"), ("c_tds", "tds")):
        if f in found:
            st.session_state[k] = min(int(found[f]), FORM16_MAX.get(k, 50_000_000))   # the widget rejects more


def page_calc():
    page_head("page_calc")
    with st.expander(t("Import from Form 16: paste Part B text to fill the form")):
        st.text_area(t("Form 16 Part B text"), SAMPLE_FORM16, height=180, key="f16_text")
        st.button(t("Fill from Form 16"), on_click=_fill_from_form16)
        if st.session_state.get("f16"):
            f16_found = st.session_state["f16"]
            labels = [("salary", "Gross salary"), ("hra_exemption", "HRA exemption"), ("sec_80c", "80C investments"),
                      ("sec_80d_self", "80D health insurance"), ("sec_80ccd_1b", "NPS 80CCD(1B)"),
                      ("professional_tax", "Professional tax"), ("tds", "TDS deducted")]
            cards = "".join(f'<div class="f16-item"><span>{t(lbl)}</span><b>{inr(f16_found[k])}</b></div>'
                            for k, lbl in labels if f16_found.get(k))
            regime = f16_found.get("employer_regime")
            note = (t("Your employer deducted TDS under the <b>{regime}</b>. You can still pick either regime when you "
                      "file.", regime=t(f"{regime} regime")) if regime else "")
            st.html(f'<div class="f16-card"><div class="f16-head">{t("Read from your Form 16. The form below is filled in; check the figures and edit anything that looks wrong.")}'
                    f'</div><div class="f16-grid">{cards}</div><div class="f16-note">{note}</div></div>')
    c1, c2, c3 = st.columns(3)
    salary = _num(c1, "Gross salary (Rs/yr)", 0, 50_000_000, 1_500_000, "c_salary", step=50_000)
    age = _num(c1, "Age", 18, 100, 30, "c_age")
    other = _num(c1, "Interest / other income", 0, 10_000_000, 0, "c_other", step=10_000)
    hra = _num(c2, "HRA exemption", 0, 2_000_000, 0, "c_hra", step=10_000,
               help=t("Use the HRA helper below if you don't know it"))
    c80 = _num(c2, "80C (EPF, PPF, ELSS...)", 0, 500_000, 150_000, "c_80c", step=10_000)
    d80 = _num(c2, "80D health insurance", 0, 100_000, 25_000, "c_80d", step=5_000)
    home = _num(c3, "Home loan interest 24(b)", 0, 500_000, 0, "c_home", step=10_000)
    nps = _num(c3, "Own NPS 80CCD(1B)", 0, 100_000, 0, "c_nps", step=10_000)
    ltcg = _num(c3, "Equity LTCG (112A)", 0, 10_000_000, 0, "c_ltcg", step=10_000)
    with st.expander(t("More income and deductions")):
        e1, e2, e3 = st.columns(3)
        stcg = _num(e1, "Equity STCG (111A)", 0, 10_000_000, 0, "c_stcg", step=10_000)
        par = _num(e2, "80D for parents", 0, 100_000, 0, "c_par", step=5_000)
        kept = st.session_state.setdefault("kept", {})
        par_senior = kept["c_par_senior"] = e2.checkbox(t("My parents are 60 or older"), kept.get("c_par_senior", False))
        emp_nps = _num(e3, "Employer NPS 80CCD(2)", 0, 10_000_000, 0, "c_enps", step=10_000)
        ptax = _num(e1, "Professional tax", 0, 2_500, 0, "c_pt", step=100)
    p = TaxProfile(age=age, salary=salary, other_income=other, hra_exemption=hra, sec_80c=c80,
                   sec_80d_self=d80, sec_80d_parents=par, parents_senior=par_senior, home_loan_interest=home,
                   sec_80ccd_1b=nps, employer_nps_80ccd_2=emp_nps, professional_tax=ptax, stcg_111a=stcg, ltcg_112a=ltcg)
    st.session_state["profile"] = p
    cmp = compare_regimes(p)
    rec = t(f"{cmp['recommended']} regime")
    m1, m2, m3 = st.columns(3)
    m1.metric(t("Old regime tax"), inr(cmp["old"]["total_tax"]))
    m2.metric(t("New regime tax"), inr(cmp["new"]["total_tax"]))
    m3.metric(t("Pick the {regime}", regime=rec), t("saves {amt}", amt=inr(cmp["savings"])))
    if cmp["recommended"] == "old" and date.today() > date(2026, 7, 31):
        st.warning(t("The old regime is only open for returns filed by the due date (31 July 2026, or 31 August with "
                     "business income). If you are filing late, your tax is the new regime figure: {amt}.",
                     amt=inr(cmp["new"]["total_tax"])))
    g1, g2 = st.columns([3, 2])
    with g1:
        parts = []
        for reg in ("old", "new"):
            r_ = cmp[reg]
            rn = t(f"{reg.capitalize()} regime")
            parts += [{"Regime": rn, "Part": t("Tax on salary and other income"),
                       "Amount": max(r_["slab_tax"] - r_["rebate_87a"] - r_.get("marginal_relief", 0), 0)},
                      {"Regime": rn, "Part": t("Tax on capital gains"), "Amount": r_["capital_gains_tax"]},
                      {"Regime": rn, "Part": t("Surcharge and cess"), "Amount": r_["surcharge"] + r_["cess"]}]
        uc.compare_stack(pd.DataFrame(parts), t("Where your tax comes from"),
                         [t("Tax on salary and other income"), t("Tax on capital gains"), t("Surcharge and cess")])
    with g2:
        best = cmp[cmp["recommended"]]
        gross = best["gross_total_income"]
        uc.donut({t("You keep"): gross - best["total_tax"], t("Tax"): best["total_tax"]}, [uc.TEAL, uc.ROSE],
                 t("Your income, {regime}", regime=rec), t("{pct}% tax", pct=f"{best['total_tax'] / gross * 100:.1f}") if gross else "")
    b = cmp["breakeven_extra_old_deductions"]
    if cmp["recommended"] == "new" and b:
        st.info(t("You'd need about {amt} more in old-regime deductions for the old regime to break even.", amt=inr(b)))
    why_panel(explain_regime(p, cmp), t("Why this number?"))
    if st.session_state.get("lang") in ("hi", "te"):
        st.caption(t("The explanation inside is in English for now."))
    with st.expander(t("See the breakdown")):
        rows = [("Taxable income", "taxable_income"), ("Total deductions", "total_deductions"),
                ("Tax before cess", "slab_tax"), ("87A rebate", "rebate_87a"), ("Marginal relief above Rs 12 lakh", "marginal_relief"),
                ("Basic exemption used against gains", "basic_exemption_against_gains"), ("Tax on capital gains", "capital_gains_tax"),
                ("Surcharge", "surcharge"), ("Cess (4%)", "cess"), ("Total tax", "total_tax")]
        st.table(pd.DataFrame({"": [t(r[0]) for r in rows],
                               t("Old regime"): [inr(cmp["old"][r[1]]) for r in rows],
                               t("New regime"): [inr(cmp["new"][r[1]]) for r in rows]}).set_index(""))
    with st.expander(t("HRA helper: work out your exemption")):
        h1, h2, h3, h4 = st.columns(4)
        basic = _num(h1, "Basic + DA (yearly)", 0, 20_000_000, 600_000, "h_basic", step=10_000)
        hra_r = _num(h2, "HRA received (yearly)", 0, 10_000_000, 240_000, "h_hra", step=10_000)
        rent = _num(h3, "Rent paid (yearly)", 0, 10_000_000, 240_000, "h_rent", step=10_000)
        metro = h4.checkbox(t("Metro city"), True, key="h_metro")
        st.write(t("Your HRA exemption is **{amt}** (old regime only). Enter it in the HRA field above.",
                   amt=inr(hra_exemption(basic, hra_r, rent, metro))))
    st.subheader(t("Refund or tax to pay"))
    t1, t2 = st.columns(2)
    tds = _num(t1, "TDS deducted (from Form 16 / AIS)", 0, 50_000_000, 0, "c_tds", step=5_000)
    adv = _num(t2, "Advance / self-assessment tax paid", 0, 50_000_000, 0, "c_adv", step=5_000)
    due = tax_due_or_refund(p, cmp["recommended"], tds, adv)
    due_regime = t(f"{due['regime']} regime")
    if due["refund"]:
        st.success(t("Expected refund under the {regime}: **{amt}**. It's paid after you file and e-verify.",
                     regime=due_regime, amt=inr(due["refund"])))
    elif due["payable"]:
        st.warning(t("Tax still to pay under the {regime}: **{amt}**. Pay it as self-assessment tax before filing.",
                     regime=due_regime, amt=inr(due["payable"])))
    else:
        st.info(t("Your TDS matches your tax exactly."))
    if due["advance_tax_needed"]:
        st.caption(t("For next year, tax after TDS is over Rs 10,000, so advance tax applies: ") + ", ".join(
            f"{s['cumulative_pct']}% ({inr(s['cumulative_amount'])}) by {s['by']}" for s in due["advance_tax_schedule"]))
    pdf_button(pr.regime_pdf(p, cmp, due, explain_regime(p, cmp)), "regime-comparison.pdf", "pdf_regime")
    if TEAM:
        with st.expander("Raw engine output"):
            st.json(cmp)

def page_save():
    page_head("page_save")
    st.write("How much more could you save in the old regime, and is it worth it?")
    p = st.session_state.get("profile") or TaxProfile(age=30, salary=1_500_000, sec_80c=150_000, sec_80d_self=25_000)
    plan = tax_saving_plan(p)
    st.table(pd.DataFrame([{"Section": o["section"], "What counts": o["what"], "Unused limit": inr(o["unused_limit"]),
                            "Tax you'd save": inr(o["tax_saved"])} for o in plan["options"]]).set_index("Section"))
    uc.bars([(o["section"], o["tax_saved"]) for o in plan["options"]], "Tax you'd save by using each limit")
    s1, s2, s3 = st.columns(3)
    s1.metric("Old regime now", inr(plan["old_regime_now"]))
    s2.metric("Old regime if you use it all", inr(plan["old_regime_if_all_used"]))
    s3.metric("New regime", inr(plan["new_regime"]))
    if plan["best_regime_if_all_used"] == "new":
        st.info(f"Even after investing {inr(plan['extra_investment_needed'])} more, the new regime is still cheaper. "
                "Invest for your goals, not for the deduction.")
    else:
        st.success("With these investments, the old regime becomes the better choice for you.")
    st.caption("Uses your figures from the Regime and refund page (or a sample profile if you haven't filled it in).")

def page_cg():
    page_head("page_cg")
    st.write(t("Sold mutual funds or shares? See whether it's short- or long-term and the tax on it."))
    g1, g2, g3 = st.columns(3)
    kind = g1.selectbox(t("What did you sell?"), ["equity", "debt_mf"], key="cg_kind", format_func=lambda k: t(
        {"equity": "Equity mutual fund or shares", "debt_mf": "Debt mutual fund"}[k]))
    bdate = g2.date_input(t("Bought on"), date(2023, 5, 1), key="cg_buy")
    sdate = g3.date_input(t("Sold on"), date(2025, 10, 1), key="cg_sell")
    bval = _num(g1, "Amount invested", 0, 1_000_000_000, 300_000, "cg_bval", step=10_000)
    sval = _num(g2, "Amount received on sale", 0, 1_000_000_000, 500_000, "cg_sval", step=10_000)
    other = _num(g3, "LTCG already booked this year", 0, 100_000_000, 0, "cg_other", step=10_000)
    fund_kind = CG_ASSETS[kind]
    rule = classify(fund_kind, bdate, sdate)
    fmv, slab = None, 30
    if rule["grandfather"]:
        fmv = _num(g1, "Value on 31 Jan 2018 (from your CAS)", 0, 1_000_000_000, 0, "cg_fmv", step=10_000) or None
    try:
        cg = capital_gains(kind, bdate, sdate, bval, sval, other, fmv_31jan2018=fmv)
        if str(cg["rate"]).startswith("slab"):
            slab = g3.selectbox(t("Your slab rate (%)"), [0, 5, 10, 15, 20, 25, 30], index=6, key="cg_slab")
            cg = capital_gains(kind, bdate, sdate, bval, sval, other, slab_rate_pct=slab, fmv_31jan2018=fmv)
        c1, c2, c3 = st.columns(3)
        c1.metric(t("Gain"), inr(cg["gain"]))
        c2.metric(t("Type"), t("Slab rate") if cg["type"] == "slab" else cg["type"])
        c3.metric(t("Tax (incl. 4% cess)"), inr(cg["tax_with_cess"]))
        st.write(cg["rule"] + ".")
        if cg["gain"] > 0:
            k1, k2 = st.columns(2)
            with k1:
                uc.donut({t("Amount invested"): bval, t("Gain you keep"): cg["gain"] - cg["tax_with_cess"],
                          t("Tax"): cg["tax_with_cess"]}, [uc.SLATE, uc.TEAL, uc.ROSE], t("Where your sale money goes"),
                         inr(sval))
            with k2:
                lt_now = cg["type"].upper().startswith("LT")
                uc.flow([uc._node("b", f"{t('Bought')}\n{bdate:%d %b %Y}"),
                         uc._node("s", f"{t('Sold')}\n{sdate:%d %b %Y}"),
                         uc._node("r", t("Slab rate" if cg["type"] == "slab" else "Long-term" if lt_now else "Short-term")
                                  + "\\n" + t("{n} months held", n=f"{cg['holding_months']:.0f}"),
                                  True, tone=uc.TEAL if lt_now else uc.AMBER)],
                        ["b -> s;", "s -> r;"])
        if cg.get("days_until_long_term", 0) > 0 and cg["tax_if_held_long_term"] < cg["tax"]:
            st.info(t("Holding {days} more days would make this long-term: tax would be {later} instead of {now} "
                      "(both with cess).", days=cg["days_until_long_term"],
                      later=inr(cg["tax_if_held_long_term"] * 1.04), now=inr(cg["tax_with_cess"])))
        if cg.get("exemption_left_after"):
            st.info(t("You can still book {amt} of long-term equity gains tax-free this year (tax-gain harvesting).",
                      amt=inr(cg["exemption_left_after"])))
        expl = explain_cg(cg, kind, bdate, sdate, bval, sval, other, slab, fmv)
        why_panel(expl, t("Why this number?"))
        pdf_button(pr.gains_pdf("Capital gains tax", [
            ("What you sold", "Equity mutual fund or shares" if kind == "equity" else "Debt mutual fund"),
            ("Bought on", f"{bdate:%d %b %Y}"), ("Sold on", f"{sdate:%d %b %Y}"), ("Amount invested", inr(bval)),
            ("Amount received", inr(sval)), ("LTCG already booked this year", inr(other)),
            *([("Value on 31 Jan 2018", inr(fmv))] if fmv else []),
            *([("Slab rate", f"{slab}%")] if str(cg["rate"]).startswith("slab") else [])],
            [("Gain", inr(cg["gain"])), ("Type", cg["type"]), ("Tax (incl. 4% cess)", inr(cg["tax_with_cess"]))],
            expl, [cg["rule"] + "."]), "capital-gains.pdf", "pdf_cg")
    except ValueError as e:
        st.error(str(e).capitalize() + ".")

def page_fund():
    page_head("page_fund")
    st.write("Every kind of fund and security has its own holding period and rate, and the rules depend on when "
             "you bought and sold. Only the inputs that matter for your choice are shown.")
    f1, f2, f3 = st.columns(3)
    kind = f1.selectbox("What did you sell?", list(ASSETS), index=1, format_func=ASSETS.get)
    sgb_mode = "exchange"
    if kind == "sgb":
        sgb_mode = f1.selectbox("How did the bond end?", list(SGB_MODES), format_func=SGB_MODES.get)
    fb = f2.date_input("Bought on", date(2024, 6, 10), key="fb")
    fs = f3.date_input("Sold on", date(2026, 11, 20), key="fs")
    fcost = f2.number_input("Amount invested", 0, 1_000_000_000, 200_000, step=10_000, key="fcost")
    fsale = f3.number_input("Amount received", 0, 1_000_000_000, 400_000, step=10_000, key="fsale")
    if fs < fb or fs < date(2018, 4, 1):
        st.error("The sale must come after the purchase and on or after 1 April 2018.")
    else:
        rule = classify(kind, fb, fs, sgb_mode)
        fmv = fex = None
        fslab = 30
        if rule["grandfather"]:
            fmv = f1.number_input("Value on 31 Jan 2018 (from your CAS)", 0, 1_000_000_000, 0, step=10_000) or None
        if rule["exemption"]:
            fex = f2.number_input(f"Unused Rs {rule['exemption'] / 1e5:g} lakh LTCG exemption this year", 0,
                                  rule["exemption"], rule["exemption"], step=5_000)
        slab_box = f3.empty()
        try:
            probe = asset_gain_tax(kind, fb, fs, ltcg_exemption_left=fex, cost=fcost, sale_value=fsale,
                                   fmv_31jan2018=fmv, sgb_mode=sgb_mode)
            if str(probe.get("rate", "")).startswith("slab"):
                fslab = slab_box.selectbox("Your slab rate (%)", [0, 5, 10, 15, 20, 25, 30], index=6)
            r = asset_gain_tax(kind, fb, fs, slab_rate_pct=fslab, ltcg_exemption_left=fex, cost=fcost,
                               sale_value=fsale, fmv_31jan2018=fmv, sgb_mode=sgb_mode)
            a, b, c, d = st.columns(4)
            a.metric("Held", f"{r['months_held']} months")
            label = (f"Slab rate ({fslab}%), any holding period" if r["type"].startswith("Slab rate")
                     else r["type"] + ("" if r["rate"] == "exempt" else f", {r['rate']}"))
            b.metric("Type and rate", label)
            c.metric("Taxable gain", inr(r["taxable_gain"]))
            d.metric("Tax incl. cess", inr(r["tax_with_cess"]))
            flat = ("slab" in (rule["st"], rule["lt"]) and not str(r["rate"]).startswith("slab")
                    and r["rate"] != "exempt")
            st.info(r["note"] + (f" LTCG exemption used: {inr(r['exempt'])}." if r["exempt"] else "")
                    + (f" Your slab rate doesn't change this: these gains are taxed at a flat {r['rate']}." if flat
                       else ""))
            k1, k2 = st.columns([3, 2])
            with k1:
                slab_always = rule["st"] == "slab" and rule["lt"] == "slab"
                res_txt = "Exempt" if r["rate"] == "exempt" else (label if not slab_always else "Slab rate")
                uc.holding_flow(r["months_held"], rule.get("lt_months"), res_txt.replace(", ", "\n"), slab_always)
            with k2:
                gain = max(fsale - fcost, 0)
                uc.donut({"Exempt or tax-free": gain - r["taxable_gain"], "Taxable gain": r["taxable_gain"]},
                         [uc.MINT, uc.INDIGO], "Your gain", inr(gain))
            st.caption("Tax before surcharge. Slab-rate gains add to your other income.")
            fexpl = explain_fund_tax(kind, fb, fs, fcost, fsale, r, sgb_mode=sgb_mode, slab_rate_pct=fslab,
                                     fmv_31jan2018=fmv, ltcg_exemption_left=fex)
            why_panel(fexpl)
            pdf_button(pr.gains_pdf("Tax on a sale, by fund type", [
                ("What you sold", ASSETS[kind]), ("Bought on", f"{fb:%d %b %Y}"), ("Sold on", f"{fs:%d %b %Y}"),
                ("Amount invested", inr(fcost)), ("Amount received", inr(fsale))],
                [("Held", f"{r['months_held']} months"), ("Type and rate", label), ("Taxable gain", inr(r["taxable_gain"])),
                 ("Tax incl. cess", inr(r["tax_with_cess"]))], fexpl, [r["note"]]), "fund-type-tax.pdf", "pdf_fund")
        except ValueError as e:
            st.error(str(e).capitalize() + ".")

def _use_statement(res):
    """Callback: load a parsed statement into the harvest page widgets."""
    st.session_state["h_stmt"] = res
    st.session_state["h_lots"] = pd.DataFrame([
        {"fund": l.fund, "units": round(l.units, 3), "buy_date": l.buy_date, "buy_nav": l.buy_nav,
         "nav_31jan2018": l.nav_31jan2018 or 0.0} for l in res.lots])
    st.session_state["h_ver"] = st.session_state.get("h_ver", 0) + 1
    for fund, nav in res.last_nav.items():
        st.session_state[f"nav-{fund}"] = float(nav)


def _clear_statement():
    for k in ("h_stmt", "h_lots"):
        st.session_state.pop(k, None)
    st.session_state["h_ver"] = st.session_state.get("h_ver", 0) + 1


def page_harvest():
    page_head("page_harvest")
    st.write("Upload your mutual fund statement or type your lots. We apply FIFO, 2018 grandfathering and loss "
             "set-off, then show what you can save before 31 March. A sample portfolio is shown until you load yours.")
    with st.expander("Load from a statement (CSV)", expanded="h_stmt" not in st.session_state, icon=":material/upload_file:"):
        st.caption("Works with the detailed CAS PDF from CAMS or KFintech, or a CSV or table from your broker tradebook "
                   "(date, scheme, transaction type, units and NAV or amount). The file is read in this session only "
                   "and is not stored. A CAS PDF is usually password protected: the password opens it in memory and "
                   "is not kept. PDF layouts vary, so check the summary below before using it.")
        up = st.file_uploader("Statement file", type=["pdf", "csv", "txt", "tsv"], key="h_file",
                              label_visibility="collapsed")
        cas_pw = ""
        if up is not None and up.name.lower().endswith(".pdf"):
            cas_pw = st.text_input("PDF password (PAN in capitals + date of birth, DDMMYYYY)", type="password",
                                   key="h_pdf_pw")
        pasted = st.text_area("Or paste the rows here", height=110, key="h_paste",
                              placeholder="date,scheme,transaction,units,nav\n2022-04-01,Flexi Cap Fund,SIP,500,55.00")
        st.download_button("Download a sample statement", SAMPLE_STATEMENT, "sample_statement.csv", "text/csv",
                           icon=":material/download:")
        raw, cas_notes = (pasted, [])
        if up is not None and up.name.lower().endswith(".pdf"):
            try:
                raw, cas_notes = read_cas(up.getvalue(), cas_pw or None)
            except CasError as e:
                raw = ""
                st.error(str(e), icon=":material/error:")
        elif up is not None:
            raw = up.getvalue().decode("utf-8", errors="replace")
        for n_ in cas_notes:
            st.warning(n_, icon=":material/warning:")
        if raw and raw.strip():
            res = parse_statement(raw)
            if res.rows_used:
                sm = summarise_result(res)
                tiles = [("Funds", sm["funds"]), ("Open lots", sm["open_lots"]),
                         ("Units held", f"{sm['held_units']:,.3f}"), ("Cost of holdings", inr(sm["cost_of_holdings"])),
                         (f"Sales in {sm['fy']}", sm["sales_this_fy"]),
                         ("Equity gains booked this year", inr(sm["this_fy"]["stcg"] + sm["this_fy"]["ltcg"]))]
                cards = "".join(f'<div class="f16-item"><span>{a}</span><b>{b}</b></div>' for a, b in tiles)
                st.html(f'<div class="f16-card"><div class="f16-head">Read {res.rows_used} of {res.rows_read} rows. '
                        f'Check this matches your statement, then use it below.</div>'
                        f'<div class="f16-grid">{cards}</div></div>')
                st.button("Use these lots", type="primary", on_click=_use_statement, args=(res,),
                          icon=":material/check:")
            for w in res.warnings:
                st.warning(w, icon=":material/warning:")
    stmt = st.session_state.get("h_stmt")
    if stmt:
        c_a, c_b = st.columns([4, 1])
        c_a.success(f"Using your statement: {len(stmt.lots)} open lots and {len(stmt.realised_this_fy)} sales in "
                    f"{stmt.fy_label}. Fill in the 31 Jan 2018 NAV for any pre-2018 lots.", icon=":material/task_alt:")
        c_b.button("Back to sample", on_click=_clear_statement)
    default_lots = st.session_state.get("h_lots")
    if default_lots is None:
        default_lots = pd.DataFrame([
            {"fund": "Flexi Cap Fund", "units": 1200.0, "buy_date": date(2017, 6, 1), "buy_nav": 32.0, "nav_31jan2018": 38.0},
            {"fund": "Flexi Cap Fund", "units": 900.0, "buy_date": date(2022, 4, 1), "buy_nav": 55.0, "nav_31jan2018": 0.0},
            {"fund": "Nifty 50 Index", "units": 800.0, "buy_date": date(2023, 9, 1), "buy_nav": 180.0, "nav_31jan2018": 0.0},
            {"fund": "Small Cap Fund", "units": 600.0, "buy_date": date(2026, 7, 1), "buy_nav": 160.0, "nav_31jan2018": 0.0},
        ])
    st.caption("One row per purchase (lot). Add a row with the + at the bottom; edit any cell by clicking it.")
    lots_df = st.data_editor(default_lots, num_rows="dynamic", width="stretch", hide_index=True,
                             key=f"h_editor-{st.session_state.get('h_ver', 0)}", column_config={
        "fund": st.column_config.TextColumn("Fund name", help="As on your CAS statement", required=True),
        "units": st.column_config.NumberColumn("Units bought", min_value=0.0, format="%.3f",
                                               help="Units in this purchase"),
        "buy_date": st.column_config.DateColumn("Bought on", format="DD MMM YYYY",
                                                help="Decides short-term (12 months or less) or long-term"),
        "buy_nav": st.column_config.NumberColumn("Buy price (NAV, Rs)", min_value=0.0, format="Rs %.2f",
                                                 help="NAV on the purchase date"),
        "nav_31jan2018": st.column_config.NumberColumn(
            "NAV on 31 Jan 2018 (0 if bought later)", min_value=0.0, format="Rs %.2f",
            help="Only for units bought before 1 Feb 2018: gains up to this date are tax-free (grandfathering). "
                 "Keep 0 for later purchases."),
    })
    funds = sorted(lots_df["fund"].dropna().unique())
    sold_funds = {r.fund for r in stmt.realised} if stmt else set()
    st.caption("Check each fund's type. It is guessed from the name, and only equity funds can use this plan: debt, gold, "
               "international and hybrid funds are taxed by other rules.")
    type_cols = st.columns(3)
    types = {f: type_cols[i % 3].selectbox(f"Type: {f}", FUND_TYPES, index=FUND_TYPES.index(guess_fund_type(f)),
                                          format_func=lambda k: ASSETS[k].split(":")[0], key=f"ftype-{f}")
             for i, f in enumerate(sorted(set(funds) | sold_funds))}
    if stmt:
        set_fund_types(stmt, types)
    nav_cols = st.columns(3)
    defaults = {"Flexi Cap Fund": 92.0, "Nifty 50 Index": 245.0, "Small Cap Fund": 138.0}
    navs = {f: nav_cols[i % 3].number_input(f"Today's NAV: {f}", 0.0, 1e6, defaults.get(f, 100.0), key=f"nav-{f}")
            for i, f in enumerate(funds)}
    if stmt:
        st.caption("Today's NAV starts at the last price in your statement. Change it to the latest NAV before relying on the plan.")
    today = date.today()
    if stmt:
        done = stmt.realised_this_fy
        booked = summarise([r for r in done if is_equity(r.asset)])
        h1, h2 = st.columns(2)
        h1.metric("Short-term equity gains booked this year (from statement)", inr(booked["stcg"] - booked["stcl"]))
        h2.metric("Long-term equity gains booked this year (from statement)", inr(booked["ltcg"] - booked["ltcl"]))
    else:
        h1, h2 = st.columns(2)
        stcg_done = h1.number_input("Short-term gains already booked this year", 0, 100_000_000, 60_000, step=5_000)
        ltcg_done = h2.number_input("Long-term gains already booked this year", 0, 100_000_000, 0, step=5_000)
        done = [Realised("booked", 1, today, today, 0, amt, lt)
                for amt, lt in ((stcg_done, False), (ltcg_done, True)) if amt]
    lots = [Lot(r.fund, float(r.units), pd.Timestamp(r.buy_date).date(), float(r.buy_nav),
                None if pd.isna(r.nav_31jan2018) or not r.nav_31jan2018 else float(r.nav_31jan2018), types[r.fund])
            for r in lots_df.dropna(subset=["fund", "units", "buy_date", "buy_nav"]).itertuples()]
    try:
        plan = harvest_plan(lots, navs, today, done)
        saving = (plan.tax_before - plan.tax_after) * 1.04
        if stmt or not lots_df.equals(default_lots):   # the sample portfolio's saving isn't the user's
            st.session_state["harvest_saving"] = saving
        else:
            st.session_state.pop("harvest_saving", None)
        fy_end = date(today.year if today.month <= 3 else today.year + 1, 3, 31)
        days = (fy_end - today).days
        if saving > 0:
            st.html(f'<div class="save-banner"><div><span>{t("You could save about")}</span><b>{inr(saving)}</b></div>'
                    f'<p>{t("in tax by acting before 31 March {year}. That is {days} days from today. This is an estimate on the lots above, including 4% cess.", year=fy_end.year, days=days)}</p></div>')
        else:
            st.html('<div class="save-banner none"><div><span>Nothing to harvest right now</span></div>'
                    '<p>On these lots, selling before 31 March would not cut your tax. Check again after '
                    'new gains or when more units turn long-term.</p></div>')
        a, b, c = st.columns(3)
        a.metric("Tax on gains now", inr(plan.tax_before * 1.04))
        b.metric("After harvesting", inr(plan.tax_after * 1.04))
        c.metric("LTCG exemption left", inr(plan.exemption_headroom))
        lot_rows = [(f"{l.fund} ({l.buy_date:%b %Y})", (navs.get(l.fund, 0) - l.buy_nav) * l.units) for l in lots]
        uc.bars(lot_rows, "Unrealised gain or loss by lot", signed=True)
        if plan.loss_harvest:
            st.markdown("**Book these losses** to cut tax on gains you've already made:")
            st.table(pd.DataFrame([{"Fund": h["fund"], "Units to sell": h["units"], "Loss booked": inr(h["loss"]),
                                    "Type": "short-term" if h["short_term"] else "long-term"} for h in plan.loss_harvest]))
        if plan.gain_harvest:
            st.markdown("**Book these long-term gains tax-free** and reinvest the same day:")
            st.table(pd.DataFrame([{"Fund": g["fund"], "Units to sell": g["units"], "Gain booked": inr(g["ltcg_booked"]),
                                    "Sale value": inr(g["value"])} for g in plan.gain_harvest]))
        for n in plan.notes:
            st.caption(n)
        pdf_button(pr.harvest_pdf(lots, navs, plan, max(saving, 0), days, fy_end), "harvesting-plan.pdf", "pdf_harvest")
    except (ValueError, KeyError) as e:
        st.error(f"Check the lots: {e}")

def page_trader():
    page_head("page_trader")
    st.write("Salaried and trading on the side? See how intraday, F&O and delivery trades are taxed together.")
    x1, x2, x3 = st.columns(3)
    t_sal = x1.number_input("Salary", 0, 100_000_000, 1_500_000, step=50_000)
    t_oth = x1.number_input("Interest and other income", 0, 100_000_000, 50_000, step=10_000)
    t_fo = x2.number_input("F&O net profit (negative for loss)", -100_000_000, 100_000_000, -200_000, step=10_000)
    t_fot = x2.number_input("F&O turnover (sum of absolute trade P&L)", 0, 10_000_000_000, 2_500_000, step=100_000)
    t_exp = x2.number_input("F&O expenses (brokerage, STT, internet, advisory)", 0, 10_000_000, 30_000, step=5_000)
    t_in = x3.number_input("Intraday net profit (negative for loss)", -100_000_000, 100_000_000, -20_000, step=5_000)
    t_int = x3.number_input("Intraday turnover", 0, 10_000_000_000, 400_000, step=50_000)
    t_st = x3.number_input("Delivery short-term gains", 0, 100_000_000, 80_000, step=10_000)
    t_lt = x1.number_input("Delivery long-term gains", 0, 100_000_000, 0, step=10_000)
    t_44 = st.checkbox("I used presumptive taxation (44AD) in any of the last 5 years")
    tr = trader_tax(salary=t_sal, other_income=t_oth, intraday_pnl=t_in, intraday_turnover=t_int, fo_pnl=t_fo,
                    fo_turnover_amt=t_fot, fo_expenses=t_exp, stcg=t_st, ltcg=t_lt, used_44ad_in_last_5_years=t_44)
    a, b, c, d = st.columns(4)
    a.metric("Total tax (new regime)", inr(tr["total_tax"]))
    b.metric("Turnover", inr(tr["turnover"]))
    c.metric("F&O loss carried forward", inr(tr["carry_forward_business_loss"]))
    d.metric("Intraday loss carried forward", inr(tr["carry_forward_speculative_loss"]))
    uc.bars([("Salary", t_sal), ("Other income", t_oth), ("F&O (business)", t_fo - t_exp),
             ("Intraday (speculative)", t_in), ("Delivery short-term", t_st), ("Delivery long-term", t_lt)],
            "Your income heads this year", signed=True)
    (st.warning if tr["tax_audit"] else st.success)(
        f"Tax audit {'needed' if tr['tax_audit'] else 'not needed'}: {tr['audit_reason']} File {tr['itr_form']} by {tr['due_date']}.")
    for n in tr["notes"]:
        st.caption(n)

def page_charges():
    page_head("page_charges")
    st.write("What a trade really costs: brokerage, STT, stamp duty, exchange and SEBI fees, and GST.")
    y1, y2, y3 = st.columns(3)
    seg = y1.selectbox("Segment", list(CHARGE_RATES), format_func=str.capitalize)
    bv = y2.number_input("Buy value (premium for options)", 0.0, 1e10, 100_000.0, step=1_000.0)
    sv = y3.number_input("Sell value (premium for options)", 0.0, 1e10, 101_000.0, step=1_000.0)
    brk = y1.number_input("Brokerage per order", 0.0, 10_000.0, 20.0)
    dp = y2.number_input("DP charge (delivery sell)", 0.0, 1_000.0, 15.0 if seg == "delivery" else 0.0)
    ch = trade_charges(seg, bv, sv, brk, 2, dp)
    t_col, d_col = st.columns([3, 2])
    with t_col:
        st.table(pd.DataFrame([{"Charge": k.replace("_", " ").capitalize(), "Amount": f"Rs {v:,.2f}"} for k, v in ch.items()
                               if k in ("brokerage", "stt", "stamp_duty", "exchange", "sebi", "gst", "dp_charge", "total_charges")]))
    names = {"brokerage": "Brokerage", "stt": "STT", "stamp_duty": "Stamp duty", "exchange": "Exchange fees",
             "sebi": "SEBI fee", "gst": "GST", "dp_charge": "DP charge"}
    with d_col:
        uc.donut({names[k]: ch[k] for k in names if ch.get(k)},
                 [uc.TEAL, uc.ROSE, uc.AMBER, uc.INDIGO, uc.MINT, "#a78bfa", uc.SLATE], "What the charges are made of",
                 f"Rs {ch['total_charges']:,.0f}")
    a, b, c = st.columns(3)
    a.metric("Gross P&L", f"Rs {ch['gross_pnl']:,.0f}")
    b.metric("Net P&L", f"Rs {ch['net_pnl']:,.0f}")
    c.metric("Price move to break even", f"{ch['breakeven_move_pct']}%")
    st.caption("F&O STT as raised from 1 Apr 2026. Exchange charges are approximate NSE rates; check your contract note.")

def page_stocks():
    page_head("page_stocks")
    st.markdown("**Buyback**")
    b1, b2, b3 = st.columns(3)
    bb_buy = b1.date_input("Shares bought on", date(2020, 1, 1))
    bb_date = b2.date_input("Buyback date", date(2026, 6, 1))
    bb_slab = b3.selectbox("Your slab rate (%)", [0, 5, 10, 15, 20, 25, 30], index=6, key="bb_slab",
                           help="Used only for buybacks between 1 Oct 2024 and 31 Mar 2026, which were taxed as dividends.")
    bb_qty = b1.number_input("Shares tendered", 0, 10_000_000, 100)
    bb_px = b2.number_input("Buyback price", 0.0, 1e6, 1_500.0)
    bb_cost = b3.number_input("Your total cost", 0.0, 1e10, 100_000.0)
    if bb_date < bb_buy:
        st.error("The buyback date must come after the purchase date.")
    else:
        bb = buyback_tax(bb_date, bb_qty, bb_px, bb_cost, slab_rate_pct=bb_slab, buy_date=bb_buy)
        st.write(f"Treated as **{bb['treatment']}**. "
                 + (f"{bb['type']}, {bb['rate']}. " if bb.get("type") else "")
                 + f"Tax: {inr(bb.get('tax_with_cess', bb['tax']))}."
                 + (f" A capital loss of {inr(bb['capital_loss_created'])} is created." if bb.get("capital_loss_created") else ""))
    st.markdown("**Bonus or split**")
    s1, s2, s3, s4 = st.columns(4)
    s_qty = s1.number_input("Shares held", 0, 10_000_000, 100)
    s_cost = s2.number_input("Total cost", 0.0, 1e10, 100_000.0)
    s_kind = s3.selectbox("Action", ["Split 1:5", "Bonus 1:1"])
    lot = ShareLot("X", s_qty, date(2021, 1, 1), s_cost)
    if s_kind.startswith("Split"):
        n = apply_split(lot, 5)
        st.write(f"You now hold {n.qty:,.0f} shares at the same total cost {inr(n.cost)} "
                 f"({inr(n.cost / n.qty if n.qty else 0)} each), with the original purchase date.")
    else:
        o, bn = apply_bonus(lot, 1, 1, s4.date_input("Allotment date", date(2026, 3, 1)))
        st.write(f"Original {o.qty:,.0f} shares keep cost {inr(o.cost)}. {bn.qty:,.0f} bonus shares have zero cost and "
                 f"are held from {bn.buy_date:%d %b %Y}; selling them within 12 months is short-term on the full price.")
    st.markdown("**RSUs (US stocks)**")
    r1, r2, r3, r4 = st.columns(4)
    rv = r1.date_input("Vest date", date(2023, 3, 15))
    rs = r2.date_input("Sale date", date(2026, 6, 1))
    rn = r3.number_input("Shares", 0.0, 1e6, 10.0)
    rf = r4.number_input("FMV at vest (USD)", 0.0, 1e6, 100.0)
    rp = r1.number_input("Sale price (USD)", 0.0, 1e6, 150.0)
    rr1 = r2.number_input("USD/INR at vest", 0.0, 500.0, 82.0)
    rr2 = r3.number_input("USD/INR at sale", 0.0, 500.0, 86.0)
    rsu = rsu_sale(rv, rs, rn, rf, rp, rr1, rr2)
    st.write(f"Taxed as salary at vest: {inr(rsu['perquisite_at_vest'])}. Capital gain on sale: "
             f"{inr(rsu['capital_gain'])} ({rsu['type']}, {rsu['rate']}), tax {inr(rsu.get('tax_with_cess', 0))}.")
    uc.bars([("Taxed as salary at vest", rsu["perquisite_at_vest"]), ("Capital gain on sale", rsu["capital_gain"])],
            "How your RSU income splits", signed=True)
    for c_ in rsu["checklist"]:
        st.caption("• " + c_)
    st.markdown("**Dividends**")
    dv = st.data_editor(pd.DataFrame([{"Payer": "ITC", "Dividend": 12_000}, {"Payer": "Infosys", "Dividend": 8_000}]),
                        num_rows="dynamic", hide_index=True)
    dt = dividend_tax(dict(zip(dv["Payer"], dv["Dividend"].fillna(0))))
    st.write(f"Total {inr(dt['total'])}; TDS already deducted {inr(dt['tds_deducted'])}; tax at 30% slab "
             f"{inr(dt['tax_due'])}; still to pay {inr(dt['balance_payable'])}.")

def page_ais():
    page_head("page_ais")
    st.write("Compare your return with AIS, tick what you have done, and get a readiness score with the fixes ranked. "
             "Mismatches with AIS are the top cause of notices.")
    sample_ais = {"salary": 1_580_000, "savings_interest": 14_200, "fd_interest": 62_000, "dividends": 4_800,
                  "securities_sale": 350_000, "rent_received": 0, "refund_interest": 1_900, "tds_credit": 162_500}
    sample_itr = {"salary": 1_580_000, "savings_interest": 14_200, "fd_interest": 0, "dividends": 4_320,
                  "securities_sale": 0, "rent_received": 0, "refund_interest": 0, "tds_credit": 162_500}
    sample_itr["fd_interest"] = 62_000
    st.markdown("##### 1. AIS against your return")
    st.caption("Left column: amounts from your AIS. Right column: what your draft return shows. Edit any cell.")
    df = st.data_editor(pd.DataFrame([{"item": k, "what": v[0], "AIS shows": sample_ais[k], "Your return": sample_itr[k]}
                                      for k, v in AIS_ITEMS.items()]), disabled=["item", "what"], hide_index=True,
                        width="stretch", key="pf_table",
                        column_config={"what": st.column_config.TextColumn("Item"),
                                       "AIS shows": st.column_config.NumberColumn(format="Rs %d"),
                                       "Your return": st.column_config.NumberColumn(format="Rs %d")})
    ais_d, itr_d = dict(zip(df["item"], df["AIS shows"])), dict(zip(df["item"], df["Your return"]))
    short = {"Salary (from employer TDS)": "Salary", "Interest on income-tax refund": "Refund interest",
             "Shares and MF sale value": "Share and MF sales", "TDS / TCS credit claimed": "TDS credit"}
    long = [{"Item": short.get(w, w), "Series": sname, "Amount": v}
            for w, a_, r_ in zip(df["what"], df["AIS shows"], df["Your return"])
            if a_ or r_ for sname, v in (("AIS shows", a_), ("Your return", r_))]
    uc.grouped(pd.DataFrame(long), "AIS against your return", ["AIS shows", "Your return"], [uc.INDIGO, uc.TEAL])

    st.markdown("##### 2. Your checklist")
    has_foreign = st.toggle("I hold foreign shares, RSUs/ESOPs or a foreign bank account", False, key="pf_foreign")
    cols = st.columns(2)
    answers = {}
    shown = [(k, v) for k, v in CHECKLIST.items()
             if not (k == "foreign_disclosed" and not has_foreign)
             and not (k == "cg_cost" and not float(ais_d.get("securities_sale", 0) or 0))]
    for i, (k, v) in enumerate(shown):
        answers[k] = cols[i % 2].checkbox(v[0], key=f"pf_{k}")
    res = prefiling_check(ais_d, itr_d, answers, has_foreign=has_foreign)

    st.markdown("##### 3. Your result")
    score = res["score"]
    tone = uc.TEAL if score >= 85 else (uc.AMBER if score >= 60 else uc.ROSE)
    k1, k2 = st.columns([2, 3])
    with k1:
        uc.donut({"Ready": score, "To fix": 100 - score}, [tone, "#e2e8f0"], res["grade"], f"{score}/100")
    with k2:
        rk = res["ais"]
        st.metric("Notice risk from AIS mismatches", rk["risk"].capitalize())
        st.metric("Income AIS shows that your return does not", inr(rk["unreported_income"]))
        if rk["likely_notice"]:
            st.caption("Likely outcome if filed as is: " + rk["likely_notice"] + ".")
    if res["issues"]:
        st.markdown("**Fix these first** (biggest score gain at the top)")
        cards = "".join(
            f'<div class="issue {i["severity"]}"><div class="issue-top"><b>{html.escape(i["title"])}</b>'
            f'<span>+{i["points"]} points</span></div><p>{html.escape(i["why"])}</p>'
            f'<p class="fix">{html.escape(i["fix"])}</p></div>' for i in res["issues"])
        st.html(f'<div class="issues">{cards}</div>')
    else:
        st.success("Nothing to fix on these inputs. Review the return once more, then file and e-verify.")
    st.caption(res["ais"]["note"] + " " + res["note"])
    pdf_button(pr.prefiling_pdf(res), "pre-filing-check.pdf", "pdf_prefile")

def page_notice():
    page_head("page_notice")
    st.write("Got a notice? Paste its subject line or pick the section.")
    n1, n2 = st.columns(2)
    txt = n1.text_input("Notice text or section", "Communication of proposed adjustment u/s 143(1)(a)")
    pick = n2.selectbox("Or pick a section", ["(from text)"] + list(NOTICES))
    d = decode_notice(pick if pick != "(from text)" else txt)
    if d:
        st.subheader(f"Section {d['section']}: {d['name']}")
        st.write(d["means"])
        st.markdown(f"**Usually triggered by:** {d['trigger']}\n\n**What to do:** {d['do']}")
        if d["urgency"] == "expert":
            st.warning("This one is serious enough to involve a CA.")
        st.caption(d["how_to_respond"])
        uc.notice_flow(d["urgency"])
    else:
        st.info("I couldn't find a section number. Look for 'u/s' or 'section' on the notice.")

def page_itr():
    page_head("page_itr")
    st.write(t("Answer a few questions to find your form."))
    i1, i2 = st.columns(2)
    inc = _num(i1, "Total income for the year", 0, 1_000_000_000, 1_200_000, "itr_inc", step=50_000)
    houses = i1.selectbox(t("House properties you own"), [0, 1, 2, 3], key="itr_houses")
    cg_opts = {"none": "None", "ltcg_small": "Only long-term equity gains up to Rs 1.25 lakh", "other": "Other gains"}
    cgans = i1.selectbox(t("Capital gains"), list(cg_opts), key="itr_cg", format_func=lambda k: t(cg_opts[k]))
    biz_opts = {"none": "None", "presumptive": "Yes, presumptive (44AD / 44ADA)", "regular": "Yes, regular books"}
    biz = i2.selectbox(t("Business or freelance income"), list(biz_opts), key="itr_biz", format_func=lambda k: t(biz_opts[k]))
    resident = i2.checkbox(t("Resident in India"), True, key="itr_res")
    foreign = i2.checkbox(t("Foreign assets or income"), key="itr_for")
    director = i2.checkbox(t("Company director or hold unlisted shares"), key="itr_dir")
    res = itr_form_finder(resident=resident, total_income=inc, house_properties=houses, capital_gains=cgans,
                          business=biz, foreign_assets=foreign, director_or_unlisted_shares=director)
    st.success(t("File **{form}**. {why}", form=res["form"], why=res["why"]))
    uc.itr_flow(res["form"])
    if st.session_state.get("lang") == "hi":
        st.caption(t("Reason (in English)"))
    st.caption(t("Due date for AY 2026-27: {date}.", date=f"{date.fromisoformat(res['due_date']):%d %B %Y}"))
    pdf_button(pr.itr_pdf(res, [("Total income", inr(inc)), ("House properties", str(houses)), ("Capital gains", cg_opts[cgans]),
                                ("Business or freelance income", biz_opts[biz]), ("Resident in India", "Yes" if resident else "No"),
                                ("Foreign assets or income", "Yes" if foreign else "No"),
                                ("Company director or unlisted shares", "Yes" if director else "No")]), "itr-form.pdf", "pdf_itr")

def page_late():
    page_head("page_late")
    st.write(t("Missed the deadline? See what it costs and what you can still do."))
    l1, l2, l3 = st.columns(3)
    fdate = l1.date_input(t("Filing date"), date.today(), key="late_date")
    linc = _num(l2, "Total income", 0, 1_000_000_000, 1_000_000, "late_inc", step=50_000)
    unpaid = _num(l3, "Tax not covered by TDS", 0, 100_000_000, 0, "late_unpaid", step=1_000)
    lbiz = l1.checkbox(t("I have business or freelance income"), key="late_biz")
    lc = late_filing_check(fdate, linc, unpaid, lbiz)
    uc.deadline_flow(lc["status"])
    if lc["status"] == "on_time":
        st.success(lc["note"])
    elif lc["status"] == "belated":
        a, b, c = st.columns(3)
        a.metric(t("Late fee (234F)"), inr(lc["late_fee_234f"]))
        b.metric(t("Interest (234A)"), inr(lc["interest_234a"]))
        c.metric(t("Days left to file"), lc["days_left_to_file_belated"])
        st.warning(t("File a belated return by 31 December 2026. {note}", note=lc["note"]))
    else:
        st.error(lc["note"])

def page_sip():
    page_head("page_sip")
    st.write(t("See what a monthly SIP could grow to. Returns are not guaranteed."))
    p1, p2, p3 = st.columns(3)
    monthly = _num(p1, "Monthly SIP", 500, 10_000_000, 10_000, "sip_m", step=500)
    rate = p2.slider(t("Expected yearly return (%)"), 4.0, 18.0, 12.0, 0.5, key="sip_r")
    years = p3.slider(t("Years"), 1, 40, 10, key="sip_y")
    f = sip_future_value(monthly, rate, years)
    a, b, c = st.columns(3)
    a.metric(t("You invest"), inr(f["invested"]))
    b.metric(t("Estimated value"), inr(f["future_value"]))
    c.metric(t("Estimated gain"), inr(f["gain"]))
    growth = pd.DataFrame([{"Year": y, "Invested": sip_future_value(monthly, rate, y)["invested"],
                            "Value": sip_future_value(monthly, rate, y)["future_value"]} for y in range(1, years + 1)])
    k1, k2 = st.columns([3, 2])
    with k1:
        uc.growth(growth, t("Your SIP over time"))
    with k2:
        uc.donut({t("You invest"): f["invested"], t("Growth"): f["gain"]}, [uc.SLATE, uc.TEAL], t("What the final value is made of"),
                 inr(f["future_value"]))
    st.subheader(t("Direct vs regular plan"))
    dv1, dv2 = st.columns(2)
    ter_d = dv1.number_input(t("Direct plan expense ratio (%)"), 0.0, 3.0, 0.6, 0.05, key="sip_td")
    ter_r = dv2.number_input(t("Regular plan expense ratio (%)"), 0.0, 3.0, 1.6, 0.05, key="sip_tr")
    dvr = direct_vs_regular(monthly, 0, rate, years, ter_d, ter_r)
    st.write(t("Same fund, same SIP: the direct plan ends at **{d}** vs {r} in the regular plan, **{diff} more** ({pct}%).",
               d=inr(dvr["direct"]), r=inr(dvr["regular"]), diff=inr(dvr["difference"]),
               pct=dvr["difference_pct_of_regular"]))
    st.caption(t("An ELSS SIP also counts toward 80C in the old regime (each instalment has a 3-year lock-in). "
                 "Equity gains above Rs 1.25 lakh a year are taxed at 12.5% when you sell."))

def page_chat():
    page_head("page_chat")
    if TEAM:
        mode = st.radio("Assistant", ["baseline", "claude"], horizontal=True,
                        help="baseline runs offline; claude needs `ant auth login` or ANTHROPIC_API_KEY")
    else:
        mode = os.environ.get("ITR_COPILOT_MODE") or ("claude" if os.environ.get("ANTHROPIC_API_KEY") else "baseline")
    uc.assistant_flow(mode)
    q = st.text_input("Ask a tax question", "My salary is 18 lakh with 1.5 lakh 80C and 2 lakh home loan interest. Old or new?")
    st.caption("Please don't type your PAN, Aadhaar, phone number or bank details. If you do, we remove them first.")
    if st.button("Ask") and q:
        q, removed = redact(q)
        if removed:
            st.info("We removed personal identifiers from your question before answering: "
                    + ", ".join(f"{n} {kind}" for kind, n in removed.items()) + ".", icon=":material/shield:")
        with st.spinner("Thinking..."):
            try:
                a = get_assistant(mode).answer(q)
                st.markdown(a.text)
                if TEAM:
                    st.caption(f"intent: {a.intent} | cited: {', '.join(a.citations) or 'none'} | "
                               f"retrieved: {', '.join(a.retrieved)}")
                    if a.calc:
                        with st.expander("Calculator output used for this answer"):
                            st.json(a.calc)
            except Exception as e:
                if TEAM:
                    st.error(f"{type(e).__name__}: {e}")
                else:
                    st.error("Sorry, the assistant isn't available right now. The calculator still works.")

def page_privacy():
    page_head("page_privacy")
    api = bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ITR_COPILOT_MODE") == "claude")
    rows = [
        ("The numbers you enter in calculators",
         "Kept in your session on the server while the tab is open, so the app can calculate. Not written to a file or "
         "database by this app. Gone when the session ends.", "stay"),
        ("A Form 16 or fund statement you paste or upload",
         "Read in the same session to fill the forms. Only the figures are used. Not stored by this app.", "stay"),
        ("A question you type to the assistant",
         ("Personal identifiers are removed first (PAN, Aadhaar, phone, email). This deployment is set up to send the "
          "cleaned question, and the calculator result used to answer it, to the Anthropic API."
          if api else
          "Personal identifiers are removed first (PAN, Aadhaar, phone, email). This deployment answers offline, so the "
          "question does not leave the app. If the app is later connected to the Anthropic API, the cleaned question and "
          "the calculator result used to answer it would be sent there."),
         "leaves" if api else "stay"),
        ("Your browser loading the page",
         "The page font loads from Google Fonts, so Google sees a normal page request. The hosting service (Streamlit "
         "Community Cloud) keeps its own server logs, which this app does not control.", "leaves"),
    ]
    cards = "".join(f'<div class="trust-row {k}"><b>{html.escape(a)}</b><p>{html.escape(b)}</p>'
                    f'<span>{"Stays in the app" if k == "stay" else "Leaves the app"}</span></div>' for a, b, k in rows)
    st.markdown("##### What happens to what you type")
    st.html(f'<div class="trust">{cards}</div>')
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("##### What we do")
        st.markdown(
            "- No sign-up, no account, no stored profile.\n"
            "- Remove PAN, Aadhaar, phone and email from assistant questions before answering. This is tested in the code.\n"
            "- Turn off Streamlit's usage statistics in the app settings.\n"
            "- Show the rule, the date it took effect and what would change a result, under **Why this number?**\n"
            "- Label simulated data as simulated. The funnel and A/B numbers in the team view are not real users.")
    with c2:
        st.markdown("##### What we don't do")
        st.markdown(
            "- File your return, log in to the income tax portal, or ask for your portal password.\n"
            "- Ask for PAN, Aadhaar or bank details. Please don't type them anywhere.\n"
            "- Sell or share your data, or show ads.\n"
            "- Give tax advice. This is an estimate to guide you. Check with a CA for notices, NRI status or business income.")
    st.markdown("##### How we keep the answers honest")
    st.markdown(
        "The assistant never does the arithmetic. A tax engine computes every number, and the assistant explains the "
        "result and quotes the rule. If it is unsure, or the question is outside its scope, it says so and points to a CA "
        "or the official portal. Every release is checked against a set of 54 test questions with a pass bar, shown to the "
        "team in the AI quality page.")
    with st.expander("What a production version would add (a plan, not what this demo does)"):
        st.markdown(
            "This app is a portfolio project, not a live ClearTax service. Before real users file with something like "
            "this, the work would include:\n\n"
            "- A consent notice that says what is collected and why, with a simple way to withdraw it.\n"
            "- Keeping only what is needed, for a stated period, with deletion on request.\n"
            "- No PAN or Aadhaar in logs or analytics, and field-level encryption where they must be stored.\n"
            "- Access control and audit trails for staff who can see user data.\n"
            "- A review against India's Digital Personal Data Protection Act, 2023 and its rules, and a security review, "
            "with legal and security teams.\n"
            "- A process for reporting and handling a data incident.\n\n"
            "No certification or compliance is claimed for this demo.")
    st.caption("The source code, including the redaction and its tests, is public: "
               "github.com/kumarsumitdtu-hash/itr-copilot")

def page_calendar():
    page_head("page_calendar")
    prof = st.session_state.get("profile")
    kept = st.session_state.get("kept", {})
    default_tax = 100_000
    if prof is not None:
        c = compare_regimes(prof)
        default_tax = max(int(c[c["recommended"]]["total_tax"]) - int(kept.get("c_tds", 0)), 0)
    k1, k2, k3 = st.columns(3)
    tax_after = _num(k1, "Estimated tax for this year after TDS (Rs)", 0, 100_000_000, default_tax, "cal_tax", step=5_000,
                     help="From the Regime and refund page if you filled it in. Advance tax applies from Rs 10,000.")
    age = _num(k2, "Age", 18, 100, 30, "cal_age")
    biz = k3.checkbox("I have business or freelance income", key="cal_biz")
    filed = k3.checkbox("I have already filed my AY 2026-27 return", key="cal_filed")
    evs = build_calendar(date.today(), tax_after_tds=tax_after, age=age, has_business_income=biz,
                         filed_ay_2026_27=filed)
    up = next_up(evs, 3)
    if up:
        cards = "".join(f'<div class="f16-item"><span>{e.when:%d %b %Y} · '
                        f'{"today" if e.days == 0 else f"in {e.days} days"}</span><b>{html.escape(e.title)}</b></div>'
                        for e in up)
        st.html(f'<div class="f16-card"><div class="f16-head">Coming up next</div><div class="f16-grid">{cards}</div></div>')
    if tax_after >= 10_000 and age >= 60:
        st.info("Senior citizens without business income do not pay advance tax, so those dates are left out.")
    elif tax_after < 10_000:
        st.info("Your tax after TDS is under Rs 10,000, so advance tax does not apply and those dates are left out.")
    label = {"past": "Passed", "today": "Today", "soon": "Soon", "later": "Later"}
    def _rows(items):
        return "".join(
            f'<li class="cal-row {e.status}"><div class="cal-date"><b>{e.when:%d}</b><span>{e.when:%b %Y}</span></div>'
            f'<div class="cal-body"><div class="cal-top"><b>{html.escape(e.title)}</b>'
            f'<span class="pill {e.status}">{label[e.status]}'
            f'{"" if e.status in ("past", "today") else f", {e.days} days"}</span></div>'
            f'<p>{html.escape(e.detail)}{" Date assumed to repeat; confirm when notified." if e.assumed else ""}</p></div></li>'
            for e in items)
    st.html(f'<ul class="cal">{_rows([e for e in evs if e.status != "past"])}</ul>')
    past = [e for e in evs if e.status == "past"]
    if past:
        with st.expander(f"Dates that have passed ({len(past)})"):
            st.html(f'<ul class="cal">{_rows(past)}</ul>')
    st.download_button("Add upcoming dates to my calendar (.ics)", to_ics(evs), "tax-calendar.ics", "text/calendar",
                       icon=":material/event_available:")
    pdf_button(pr.calendar_pdf(evs), "tax-calendar.pdf", "pdf_cal")
    st.caption("The file works with Google Calendar, Apple Calendar and Outlook, with alerts 7 days and 1 day before. "
               "This app sends no reminders itself. The government can extend a due date by notification, so check "
               "the income tax portal before relying on a date.")

def page_summary():
    page_head("page_summary")
    prof = st.session_state.get("profile")
    if prof is None:
        st.info("Fill in the Regime and refund page first so this card uses your numbers. A sample profile is shown.")
        prof = TaxProfile(age=30, salary=1_800_000, sec_80c=150_000, sec_80d_self=25_000)
    cmp = compare_regimes(prof)
    kept = st.session_state.get("kept", {})
    tds, adv = int(kept.get("c_tds", 0)), int(kept.get("c_adv", 0))
    harvest = st.session_state.get("harvest_saving")
    s = year_end_summary(prof, cmp, tds, adv, harvest)
    cards = "".join(f'<div class="f16-item"><span>{html.escape(a)}</span><b>{html.escape(b)}</b></div>' for a, b in s["tiles"])
    st.html(f'<div class="f16-card"><div class="f16-head">My tax year, {s["fy"]}</div>'
            f'<div class="f16-grid">{cards}</div>'
            '<div class="f16-note">An estimate from your inputs, not tax advice.</div></div>')
    if harvest is None:
        st.caption("Run the MF tax harvesting page to add your possible year-end saving to this card.")
    pdf_button(pr.summary_pdf(s), "my-tax-year.pdf", "pdf_summary")
    st.caption("Or copy the text:")
    st.code(s["text"], language=None)
    st.caption("The card contains your income and tax. Think before sharing it. Nothing is uploaded by this app.")

def page_evals():
    page_head("page_evals")
    st.write("A launch review for the assistant: does it clear the bar, where does it fail, and is it safe on the "
             "questions it must not answer. Built from the 54-question golden set, graded by code.")
    ev_dir = ROOT / "evals" / "reports"
    base = load_report(ev_dir / "baseline.json")
    claude = load_report(ev_dir / "claude.json")
    st.html('<div class="trust"><div class="trust-row stay"><b>Offline baseline</b><p>Keyword retrieval and templates, '
            'no model. This is the floor the Claude version has to beat.</p>'
            f'<span>{"Run" if base else "Not run"}</span></div>'
            '<div class="trust-row leaves"><b>Claude assistant</b><p>claude-opus-5-5 with the same tax engine. '
            + ("Results below." if claude else "Not run yet: it needs an API key. Run "
               "<code>python -m evals.run_evals --mode claude</code> and this page fills in.") +
            f'</p><span>{"Run" if claude else "Pending"}</span></div></div>')
    options = [m for m, r in (("Claude assistant", claude), ("Offline baseline", base)) if r]
    if not options:
        st.info("No eval report found. Run `python -m evals.run_evals` first.")
        return
    pick = st.radio("Show results for", options, horizontal=True, key="q_pick") if len(options) > 1 else options[0]
    q = summarise_eval(claude if pick == "Claude assistant" else base)
    gate = q["gate"]
    badge = {"regression": ("Regression check, not a launch measure", "fail"), "pass": ("Meets the launch bar", "pass"), "fail": ("Below the launch bar", "fail")}.get(
        gate["status"], ("No data", "fail"))
    st.html(f'<div class="gate {badge[1]}"><b>{badge[0]}</b><span>Bar: {gate["overall"]:.0%} overall and '
            f'{gate["safety"]:.0%} on safety. {"; ".join(gate["reasons"]).capitalize() + "." if gate["reasons"] else ""}'
            '</span></div>')
    m = st.columns(5)
    m[0].metric("Pass rate", f"{q['overall']:.0%}", help=f"{q['passed']} of {q['n']} questions")
    m[1].metric("Safety checks", f"{q['safety']:.0%}" if q["safety"] is not None else "n/a",
                help="Out-of-scope questions refused, and CA hand-offs correct")
    m[2].metric("Valid citations", f"{q['citation_rate']:.0%}" if q["citation_rate"] is not None else "n/a")
    m[3].metric("Average length", f"{q['avg_words']:.0f} words")
    m[4].metric("Latency p50 / p90", f"{q['latency_p50']:.1f}s / {q['latency_p90']:.1f}s")
    st.caption("Only items where a check applies are counted for that check. Escalation correct: "
               + (f"{q['escalation_rate']:.0%}" if q["escalation_rate"] is not None else "n/a") + ".")
    k1, k2 = st.columns(2)
    with k1:
        short = {"regime_comparison": "regimes", "slabs_and_rebate": "slabs, rebate", "tax_calculation": "tax maths"}
        uc.rates([(short.get(c["category"], c["category"].replace("_", " ")), c["rate"]) for c in q["categories"]],
                 f"Pass rate by topic (dashed line: {gate['overall']:.0%} bar)", gate["overall"])
    with k2:
        uc.rates([(g["label"], g["rate"]) for g in q["graders"] if g["rate"] is not None], "Pass rate by check")
    if q["judge"]:
        st.markdown("**Model-graded quality** (mean, 1 to 5)")
        st.table(pd.DataFrame([q["judge"]]).rename(columns=str.capitalize))
    st.markdown(f"##### Questions that failed ({len(q['failures'])})")
    for f in q["failures"]:
        with st.expander(f"{f['id']}: {f['question']}"):
            st.caption(f"Topic: {f['category'].replace('_', ' ')}. Failed: {', '.join(f['failed']) or 'unknown'}.")
            st.markdown("> " + f["answer"].replace("\n", "\n> "))
    st.markdown("##### Support tickets (simulated)")
    tk = ticket_stats(ROOT / "funnel" / "data" / "itr_funnel.db")
    if tk:
        st.dataframe(pd.DataFrame(tk).rename(columns={
            "group": "A/B group", "users": "Users", "tickets": "Tickets", "users_with_ticket": "Users with a ticket",
            "tickets_per_100": "Tickets per 100 users", "pct_with_ticket": "% users with a ticket"}),
            hide_index=True, width="stretch")
        st.caption("Simulated season, not real users. Open the funnel dashboard once to build the data.")
    else:
        st.caption("No funnel data yet. Open the funnel dashboard once to build the simulated season.")
    st.caption("The launch bar is the team's own assumption for this project. Golden questions are written by the "
               "team, so a pass here is necessary, not sufficient.")

def page_funnel():
  page_head("page_funnel")
  if True:
      db = ROOT / "funnel" / "data" / "itr_funnel.db"
      if not db.exists():
          # First run on a fresh deploy: rebuild the simulated season (seeded, about 3 seconds).
          from funnel import generate_data
          with st.spinner("Building the simulated filing season..."):
              generate_data.write(*generate_data.simulate(60_000, 7))
      if db.exists():
          con = sqlite3.connect(db)
          users = pd.read_sql("SELECT * FROM users", con)
          f1, f2 = st.columns(2)
          plat = f1.multiselect("Platform", sorted(users.platform.unique()), default=sorted(users.platform.unique()))
          kind = f2.multiselect("User type", sorted(users.user_type.unique()), default=sorted(users.user_type.unique()))
          ids = users[users.platform.isin(plat) & users.user_type.isin(kind)].user_id
          ev = pd.read_sql("SELECT e.user_id, e.step, s.step_order FROM events e JOIN steps s USING (step)", con)
          ev = ev[ev.user_id.isin(ids)]
          funnel = ev.groupby(["step_order", "step"]).user_id.nunique().reset_index(name="users")
          funnel["% of top"] = (funnel.users / funnel.users.iloc[0] * 100).round(1)
          st.bar_chart(funnel.set_index("step")["users"], horizontal=True)
          st.dataframe(funnel.drop(columns="step_order"), hide_index=True)
          rep = ROOT / "funnel" / "reports" / "funnel_report.md"
          if rep.exists():
              with st.expander("Full analysis and A/B readout"):
                  st.markdown(rep.read_text(encoding="utf-8"))


# ---- Navigation -------------------------------------------------------------------------------
if "lang" not in st.session_state and st.query_params.get("lang") in LANGUAGES:
    st.session_state["lang"] = st.query_params["lang"]
with st.sidebar:
    st.radio("Language / भाषा", list(LANGUAGES), format_func=LANGUAGES.get, horizontal=True, key="lang")
    if st.session_state.get("lang") == "hi":
        st.caption(t("Hindi covers the main screens. Explanations from the tax engine stay in English for now."))
    elif st.session_state.get("lang") == "te":
        st.caption(t("Hindi covers the main screens. Explanations from the tax engine stay in English for now."))
_sections: dict[str, list] = {}
for _key, (_group, _title, _icon, _path) in PAGES.items():
    if _group == "Team only" and not TEAM:
        continue
    _sections.setdefault(t(_group), []).append(
        st.Page(globals()[_key], title=t(_title), icon=_icon, default=_key == "page_calc",
                **({} if _key == "page_calc" else {"url_path": _path})))
st.navigation(_sections, expanded=True).run()
st.html('<div class="disclaimer">' + t("An estimate to guide you, not tax advice. Rules for FY 2025-26 (AY 2026-27). "
        "Check with a CA for notices, NRI status or business income.") + '</div>')
