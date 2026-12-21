"""Streamlit app: regime calculator and tax assistant for users.

Users see only the calculator and the assistant. The product team's views
(eval scorecard, funnel dashboard, A/B readout, debug details) are hidden
unless team mode is on:

    streamlit run app.py                      # what users see
    ITR_COPILOT_TEAM=1 streamlit run app.py   # team mode
    (or open the app with ?team=1)
"""

import os
import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

from itr_copilot.assistant import get_assistant, inr
from datetime import date

from itr_copilot.compliance import AIS_ITEMS, NOTICES, SAMPLE_FORM16, decode_notice, parse_form16, reconcile_ais
from itr_copilot.investments import direct_vs_regular, sip_future_value
from itr_copilot.markets import (ASSETS, SGB_MODES, classify, CHARGE_RATES, ShareLot, apply_bonus, apply_split, asset_gain_tax,
                                 buyback_tax, dividend_tax, rsu_sale, trade_charges, trader_tax)
from itr_copilot.portfolio import Lot, Realised, harvest_plan
from itr_copilot.tax_engine import FY, TaxProfile, compare_regimes, hra_exemption
import ui_charts as uc
from itr_copilot.tools import (capital_gains, itr_form_finder, late_filing_check, tax_due_or_refund,
                               tax_saving_plan)

ROOT = Path(__file__).parent
TEAM = os.environ.get("ITR_COPILOT_TEAM") == "1" or st.query_params.get("team") == "1"

st.set_page_config(page_title="ITR Copilot", page_icon=":material/receipt_long:", layout="wide")

PAGES = {
    # key: (group, title, icon, url path)
    "page_calc": ("Filing", "Regime and refund", ":material/calculate:", "regime"),
    "page_save": ("Filing", "Save more tax", ":material/savings:", "save-tax"),
    "page_itr": ("Filing", "Which ITR form?", ":material/description:", "itr-form"),
    "page_late": ("Filing", "Deadlines and late fees", ":material/event:", "late-filing"),
    "page_cg": ("Mutual funds", "Capital gains", ":material/trending_up:", "capital-gains"),
    "page_fund": ("Mutual funds", "Tax by fund type", ":material/category:", "fund-type"),
    "page_harvest": ("Mutual funds", "MF tax harvesting", ":material/agriculture:", "harvesting"),
    "page_sip": ("Mutual funds", "SIP planner", ":material/show_chart:", "sip"),
    "page_trader": ("Stocks and trading", "Trader tax (F&O, intraday)", ":material/candlestick_chart:", "trader-tax"),
    "page_charges": ("Stocks and trading", "Trade charges", ":material/receipt:", "trade-charges"),
    "page_stocks": ("Stocks and trading", "Stocks, RSUs and dividends", ":material/account_balance:", "stocks"),
    "page_ais": ("After filing", "AIS check", ":material/fact_check:", "ais"),
    "page_notice": ("After filing", "Notice help", ":material/mail:", "notices"),
    "page_chat": ("Ask", "Ask a tax question", ":material/chat:", "ask"),
    "page_evals": ("Team only", "Eval scorecard", ":material/rule:", "evals"),
    "page_funnel": ("Team only", "Funnel dashboard", ":material/filter_alt:", "funnel"),
}

st.html("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
:root { --ink:#0f172a; --muted:#64748b; --line:#e2e8f0; --brand:#0f766e; --brand-soft:#ccfbf1; --mint:#b8f5d0; }
html, body, .stApp, button, input, textarea, select, [data-testid="stMarkdownContainer"] { font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif !important; }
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
.page-title { font-size: 1.9rem; font-weight: 700; letter-spacing: -0.02em; color: var(--ink); margin: 10px 0 2px; line-height: 1.2; }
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
.disclaimer { color: #94a3b8; font-size: 0.78rem; margin-top: 2.5rem; border-top: 1px solid #f1f5f9; padding-top: 0.8rem; }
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
    "page_ais": "Catch mismatches before the tax department does.",
    "page_notice": "What your notice means and what to do next.",
    "page_chat": "Plain-English answers, with the rules they rely on.",
    "page_evals": "How well the assistant answers, question by question.",
    "page_funnel": "Where filers drop off (simulated season).",
}

GROUP_COLORS = {  # tint, text
    "Filing": ("#ccfbf1", "#0f766e"), "Mutual funds": ("#dcfce7", "#15803d"),
    "Stocks and trading": ("#e0e7ff", "#4338ca"), "After filing": ("#fef3c7", "#b45309"),
    "Ask": ("#f3e8ff", "#7e22ce"), "Team only": ("#f1f5f9", "#334155"),
}


def page_head(key: str) -> None:
    group, title, _, _ = PAGES[key]
    tint, fg = GROUP_COLORS[group]
    st.html(f'<div class="hero" style="--tint:{tint};--fg:{fg}"><div><span class="eyebrow">{group}</span>'
            f'<div class="page-title">{title}</div><p class="page-sub">{SUBS.get(key, "")}</p></div>'
            f'{uc.art(group, fg)}</div>')


st.logo(str(ROOT / "assets" / "logo.svg"), size="large")


def page_calc():
    page_head("page_calc")
    with st.expander("Import from Form 16: paste Part B text to fill the form"):
        f16_text = st.text_area("Form 16 Part B text", SAMPLE_FORM16, height=180)
        if st.button("Fill from Form 16"):
            st.session_state["f16"] = parse_form16(f16_text)
        if st.session_state.get("f16"):
            f16_found = st.session_state["f16"]
            labels = [("salary", "Gross salary"), ("hra_exemption", "HRA exemption"), ("sec_80c", "80C investments"),
                      ("sec_80d_self", "80D health insurance"), ("sec_80ccd_1b", "NPS 80CCD(1B)"),
                      ("professional_tax", "Professional tax"), ("tds", "TDS deducted")]
            cards = "".join(f'<div class="f16-item"><span>{lbl}</span><b>{inr(f16_found[k])}</b></div>'
                            for k, lbl in labels if f16_found.get(k))
            regime = f16_found.get("employer_regime")
            note = (f"Your employer deducted TDS under the <b>{regime} regime</b>. You can still pick either regime "
                    "when you file." if regime else "")
            st.html(f'<div class="f16-card"><div class="f16-head">Read from your Form 16. The form below is filled in; '
                    f'check the figures and edit anything that looks wrong.</div><div class="f16-grid">{cards}</div>'
                    f'<div class="f16-note">{note}</div></div>')
    f16 = st.session_state.get("f16", {})
    c1, c2, c3 = st.columns(3)
    salary = c1.number_input("Gross salary (Rs/yr)", 0, 50_000_000, int(f16.get("salary", 1_500_000)), step=50_000)
    age = c1.number_input("Age", 18, 100, 30)
    other = c1.number_input("Interest / other income", 0, 10_000_000, 0, step=10_000)
    hra = c2.number_input("HRA exemption", 0, 2_000_000, int(f16.get("hra_exemption", 0)), step=10_000,
                          help="Use the HRA helper below if you don't know it")
    c80 = c2.number_input("80C (EPF, PPF, ELSS...)", 0, 500_000, int(f16.get("sec_80c", 150_000)), step=10_000)
    d80 = c2.number_input("80D health insurance", 0, 100_000, int(f16.get("sec_80d_self", 25_000)), step=5_000)
    home = c3.number_input("Home loan interest 24(b)", 0, 500_000, 0, step=10_000)
    nps = c3.number_input("Own NPS 80CCD(1B)", 0, 100_000, int(f16.get("sec_80ccd_1b", 0)), step=10_000)
    ltcg = c3.number_input("Equity LTCG (112A)", 0, 10_000_000, 0, step=10_000)
    p = TaxProfile(age=age, salary=salary, other_income=other, hra_exemption=hra, sec_80c=c80,
                   sec_80d_self=d80, home_loan_interest=home, sec_80ccd_1b=nps, ltcg_112a=ltcg)
    st.session_state["profile"] = p
    cmp = compare_regimes(p)
    m1, m2, m3 = st.columns(3)
    m1.metric("Old regime tax", inr(cmp["old"]["total_tax"]))
    m2.metric("New regime tax", inr(cmp["new"]["total_tax"]))
    m3.metric(f"Pick the {cmp['recommended']} regime", f"saves {inr(cmp['savings'])}")
    g1, g2 = st.columns([3, 2])
    with g1:
        parts = []
        for reg in ("old", "new"):
            r_ = cmp[reg]
            parts += [{"Regime": f"{reg.capitalize()} regime", "Part": "Tax on salary and other income",
                       "Amount": max(r_["slab_tax"] - r_["rebate_87a"] - r_.get("marginal_relief", 0), 0)},
                      {"Regime": f"{reg.capitalize()} regime", "Part": "Tax on capital gains", "Amount": r_["capital_gains_tax"]},
                      {"Regime": f"{reg.capitalize()} regime", "Part": "Surcharge and cess", "Amount": r_["surcharge"] + r_["cess"]}]
        uc.compare_stack(pd.DataFrame(parts), "Where your tax comes from")
    with g2:
        best = cmp[cmp["recommended"]]
        gross = best["gross_total_income"]
        uc.donut({"You keep": gross - best["total_tax"], "Tax": best["total_tax"]}, [uc.TEAL, uc.ROSE],
                 f"Your income, {cmp['recommended']} regime", f"{best['total_tax'] / gross * 100:.1f}% tax" if gross else "")
    b = cmp["breakeven_extra_old_deductions"]
    if cmp["recommended"] == "new" and b:
        st.info(f"You'd need about {inr(b)} more in old-regime deductions for the old regime to break even.")
    with st.expander("See the breakdown"):
        rows = [("Taxable income", "taxable_income"), ("Total deductions", "total_deductions"),
                ("Tax before cess", "slab_tax"), ("87A rebate", "rebate_87a"), ("Tax on capital gains", "capital_gains_tax"),
                ("Surcharge", "surcharge"), ("Cess (4%)", "cess"), ("Total tax", "total_tax")]
        st.table(pd.DataFrame({"": [r[0] for r in rows],
                               "Old regime": [inr(cmp["old"][r[1]]) for r in rows],
                               "New regime": [inr(cmp["new"][r[1]]) for r in rows]}).set_index(""))
    with st.expander("HRA helper: work out your exemption"):
        h1, h2, h3, h4 = st.columns(4)
        basic = h1.number_input("Basic + DA (yearly)", 0, 20_000_000, 600_000, step=10_000)
        hra_r = h2.number_input("HRA received (yearly)", 0, 10_000_000, 240_000, step=10_000)
        rent = h3.number_input("Rent paid (yearly)", 0, 10_000_000, 240_000, step=10_000)
        metro = h4.checkbox("Metro city", True)
        st.write(f"Your HRA exemption is **{inr(hra_exemption(basic, hra_r, rent, metro))}** "
                 "(old regime only). Enter it in the HRA field above.")
    st.subheader("Refund or tax to pay")
    t1, t2 = st.columns(2)
    tds = t1.number_input("TDS deducted (from Form 16 / AIS)", 0, 50_000_000, int(f16.get("tds", 100_000)), step=5_000)
    adv = t2.number_input("Advance / self-assessment tax paid", 0, 50_000_000, 0, step=5_000)
    due = tax_due_or_refund(p, cmp["recommended"], tds, adv)
    if due["refund"]:
        st.success(f"Expected refund under the {due['regime']} regime: **{inr(due['refund'])}**. "
                   "It's paid after you file and e-verify.")
    elif due["payable"]:
        st.warning(f"Tax still to pay under the {due['regime']} regime: **{inr(due['payable'])}**. "
                   "Pay it as self-assessment tax before filing.")
    else:
        st.info("Your TDS matches your tax exactly.")
    if due["advance_tax_needed"]:
        st.caption("For next year, tax after TDS is over Rs 10,000, so advance tax applies: " + ", ".join(
            f"{s['cumulative_pct']}% ({inr(s['cumulative_amount'])}) by {s['by']}" for s in due["advance_tax_schedule"]))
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
    st.write("Sold mutual funds or shares? See whether it's short- or long-term and the tax on it.")
    g1, g2, g3 = st.columns(3)
    asset = g1.selectbox("What did you sell?", ["Equity mutual fund or shares", "Debt mutual fund (bought after Mar 2023)"])
    bdate = g2.date_input("Bought on", date(2023, 5, 1))
    sdate = g3.date_input("Sold on", date(2025, 10, 1))
    bval = g1.number_input("Amount invested", 0, 1_000_000_000, 300_000, step=10_000)
    sval = g2.number_input("Amount received on sale", 0, 1_000_000_000, 500_000, step=10_000)
    other = g3.number_input("LTCG already booked this year", 0, 100_000_000, 0, step=10_000)
    try:
        cg = capital_gains("equity" if asset.startswith("Equity") else "debt_mf", bdate, sdate, bval, sval, other)
        c1, c2, c3 = st.columns(3)
        c1.metric("Gain", inr(cg["gain"]))
        c2.metric("Type", cg["type"])
        c3.metric("Tax (incl. 4% cess)", inr(cg["tax_with_cess"]))
        st.write(cg["rule"] + ".")
        if cg["gain"] > 0:
            k1, k2 = st.columns(2)
            with k1:
                uc.donut({"Amount invested": bval, "Gain you keep": cg["gain"] - cg["tax_with_cess"],
                          "Tax": cg["tax_with_cess"]}, [uc.SLATE, uc.TEAL, uc.ROSE], "Where your sale money goes",
                         inr(sval))
            with k2:
                lt_now = cg["type"].upper().startswith("LT")
                uc.flow([uc._node("b", f"Bought\n{bdate:%d %b %Y}"),
                         uc._node("s", f"Sold\n{sdate:%d %b %Y}"),
                         uc._node("r", ("Long-term" if lt_now else "Short-term") + f"\\n{cg['holding_months']:.0f} months held",
                                  True, tone=uc.TEAL if lt_now else uc.AMBER)],
                        ["b -> s;", "s -> r;"])
        if cg.get("days_until_long_term", 0) > 0 and cg["tax_if_held_long_term"] < cg["tax"]:
            st.info(f"Holding {cg['days_until_long_term']} more days would make this long-term: tax would be "
                    f"{inr(cg['tax_if_held_long_term'])} instead of {inr(cg['tax'])}.")
        if cg.get("exemption_left_after"):
            st.info(f"You can still book {inr(cg['exemption_left_after'])} of long-term equity gains tax-free this year "
                    "(tax-gain harvesting).")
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
        except ValueError as e:
            st.error(str(e).capitalize() + ".")

def page_harvest():
    page_head("page_harvest")
    st.write("Enter your mutual fund lots (from your CAS statement). We apply FIFO, 2018 grandfathering and loss "
             "set-off, then suggest gain and loss harvesting before 31 March. Sample portfolio shown.")
    default_lots = pd.DataFrame([
        {"fund": "Flexi Cap Fund", "units": 1200.0, "buy_date": date(2017, 6, 1), "buy_nav": 32.0, "nav_31jan2018": 38.0},
        {"fund": "Flexi Cap Fund", "units": 900.0, "buy_date": date(2022, 4, 1), "buy_nav": 55.0, "nav_31jan2018": 0.0},
        {"fund": "Nifty 50 Index", "units": 800.0, "buy_date": date(2023, 9, 1), "buy_nav": 180.0, "nav_31jan2018": 0.0},
        {"fund": "Small Cap Fund", "units": 600.0, "buy_date": date(2026, 7, 1), "buy_nav": 160.0, "nav_31jan2018": 0.0},
    ])
    st.caption("One row per purchase (lot). Add a row with the + at the bottom; edit any cell by clicking it.")
    lots_df = st.data_editor(default_lots, num_rows="dynamic", width="stretch", hide_index=True, column_config={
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
    nav_cols = st.columns(max(len(funds), 1))
    defaults = {"Flexi Cap Fund": 92.0, "Nifty 50 Index": 245.0, "Small Cap Fund": 138.0}
    navs = {f: nav_cols[i].number_input(f"Today's NAV: {f}", 0.0, 1e6, defaults.get(f, 100.0), key=f"nav-{f}")
            for i, f in enumerate(funds)}
    h1, h2 = st.columns(2)
    stcg_done = h1.number_input("Short-term gains already booked this year", 0, 100_000_000, 60_000, step=5_000)
    ltcg_done = h2.number_input("Long-term gains already booked this year", 0, 100_000_000, 0, step=5_000)
    today = date.today()
    lots = [Lot(r.fund, float(r.units), pd.Timestamp(r.buy_date).date(), float(r.buy_nav),
                None if pd.isna(r.nav_31jan2018) or not r.nav_31jan2018 else float(r.nav_31jan2018))
            for r in lots_df.dropna(subset=["fund", "units", "buy_date", "buy_nav"]).itertuples()]
    done = [Realised("booked", 1, today, today, 0, amt, lt) for amt, lt in ((stcg_done, False), (ltcg_done, True)) if amt]
    try:
        plan = harvest_plan(lots, navs, today, done)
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
    b1, b2, b3, b4 = st.columns(4)
    bb_date = b1.date_input("Buyback date", date(2026, 6, 1))
    bb_qty = b2.number_input("Shares tendered", 0, 10_000_000, 100)
    bb_px = b3.number_input("Buyback price", 0.0, 1e6, 1_500.0)
    bb_cost = b4.number_input("Your total cost", 0.0, 1e10, 100_000.0)
    bb = buyback_tax(bb_date, bb_qty, bb_px, bb_cost, buy_date=date(2020, 1, 1))
    st.write(f"Treated as **{bb['treatment']}**. Tax: {inr(bb.get('tax_with_cess', bb['tax']))}."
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
    st.write("Check your return against AIS before filing. Mismatches are the top cause of notices.")
    rows = []
    sample_ais = {"salary": 1_580_000, "savings_interest": 14_200, "fd_interest": 62_000, "dividends": 4_800,
                  "securities_sale": 350_000, "rent_received": 0, "refund_interest": 1_900, "tds_credit": 162_500}
    sample_itr = {"salary": 1_580_000, "savings_interest": 14_200, "fd_interest": 0, "dividends": 4_320,
                  "securities_sale": 0, "rent_received": 0, "refund_interest": 0, "tds_credit": 162_500}
    df = st.data_editor(pd.DataFrame([{"item": k, "what": v[0], "AIS shows": sample_ais[k], "Your return": sample_itr[k]}
                                      for k, v in AIS_ITEMS.items()]), disabled=["item", "what"], hide_index=True,
                        width="stretch")
    res = reconcile_ais(dict(zip(df["item"], df["AIS shows"])), dict(zip(df["item"], df["Your return"])))
    long = [{"Item": w, "Series": sname, "Amount": v} for w, a_, r_ in zip(df["what"], df["AIS shows"], df["Your return"])
            if a_ or r_ for sname, v in (("AIS shows", a_), ("Your return", r_))]
    uc.grouped(pd.DataFrame(long), "AIS against your return", ["AIS shows", "Your return"], [uc.INDIGO, uc.TEAL])
    {"high": st.error, "medium": st.warning, "low": st.success}[res["risk"]](
        f"Notice risk: **{res['risk']}**. Unreported income: {inr(res['unreported_income'])}.")
    for f in res["flags"]:
        st.markdown(f"- **{f['label']}**: AIS {inr(f['ais'])}, your return {inr(f['itr'])}. "
                    f"Fix in {f['schedule']}: {f['fix']}")
    st.caption(res["note"])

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
    st.write("Answer a few questions to find your form.")
    i1, i2 = st.columns(2)
    inc = i1.number_input("Total income for the year", 0, 1_000_000_000, 1_200_000, step=50_000)
    houses = i1.selectbox("House properties you own", [0, 1, 2, 3])
    cgans = i1.selectbox("Capital gains", ["None", "Only long-term equity gains up to Rs 1.25 lakh", "Other gains"])
    biz = i2.selectbox("Business or freelance income", ["None", "Yes, presumptive (44AD / 44ADA)", "Yes, regular books"])
    resident = i2.checkbox("Resident in India", True)
    foreign = i2.checkbox("Foreign assets or income")
    director = i2.checkbox("Company director or hold unlisted shares")
    res = itr_form_finder(resident=resident, total_income=inc, house_properties=houses,
                          capital_gains={"None": "none", "Other gains": "other"}.get(cgans, "ltcg_small"),
                          business={"None": "none", "Yes, regular books": "regular"}.get(biz, "presumptive"),
                          foreign_assets=foreign, director_or_unlisted_shares=director)
    st.success(f"File **{res['form']}**. {res['why']}")
    uc.itr_flow(res["form"])
    st.caption(f"Due date for AY 2026-27: {date.fromisoformat(res['due_date']):%d %B %Y}.")

def page_late():
    page_head("page_late")
    st.write("Missed the deadline? See what it costs and what you can still do.")
    l1, l2, l3 = st.columns(3)
    fdate = l1.date_input("Filing date", date.today())
    linc = l2.number_input("Total income", 0, 1_000_000_000, 1_000_000, step=50_000)
    unpaid = l3.number_input("Tax not covered by TDS", 0, 100_000_000, 0, step=1_000)
    lbiz = l1.checkbox("I have business or freelance income")
    lc = late_filing_check(fdate, linc, unpaid, lbiz)
    uc.deadline_flow(lc["status"])
    if lc["status"] == "on_time":
        st.success(lc["note"])
    elif lc["status"] == "belated":
        a, b, c = st.columns(3)
        a.metric("Late fee (234F)", inr(lc["late_fee_234f"]))
        b.metric("Interest (234A)", inr(lc["interest_234a"]))
        c.metric("Days left to file", lc["days_left_to_file_belated"])
        st.warning(f"File a belated return by 31 December 2026. {lc['note']}")
    else:
        st.error(lc["note"])

def page_sip():
    page_head("page_sip")
    st.write("See what a monthly SIP could grow to. Returns are not guaranteed.")
    p1, p2, p3 = st.columns(3)
    monthly = p1.number_input("Monthly SIP", 500, 10_000_000, 10_000, step=500)
    rate = p2.slider("Expected yearly return (%)", 4.0, 18.0, 12.0, 0.5)
    years = p3.slider("Years", 1, 40, 10)
    f = sip_future_value(monthly, rate, years)
    a, b, c = st.columns(3)
    a.metric("You invest", inr(f["invested"]))
    b.metric("Estimated value", inr(f["future_value"]))
    c.metric("Estimated gain", inr(f["gain"]))
    growth = pd.DataFrame([{"Year": y, "Invested": sip_future_value(monthly, rate, y)["invested"],
                            "Value": sip_future_value(monthly, rate, y)["future_value"]} for y in range(1, years + 1)])
    k1, k2 = st.columns([3, 2])
    with k1:
        uc.growth(growth, "Your SIP over time")
    with k2:
        uc.donut({"You invest": f["invested"], "Growth": f["gain"]}, [uc.SLATE, uc.TEAL], "What the final value is made of",
                 inr(f["future_value"]))
    st.subheader("Direct vs regular plan")
    dv1, dv2 = st.columns(2)
    ter_d = dv1.number_input("Direct plan expense ratio (%)", 0.0, 3.0, 0.6, 0.05)
    ter_r = dv2.number_input("Regular plan expense ratio (%)", 0.0, 3.0, 1.6, 0.05)
    dvr = direct_vs_regular(monthly, 0, rate, years, ter_d, ter_r)
    st.write(f"Same fund, same SIP: the direct plan ends at **{inr(dvr['direct'])}** vs {inr(dvr['regular'])} in "
             f"the regular plan, **{inr(dvr['difference'])} more** ({dvr['difference_pct_of_regular']}%).")
    st.caption("An ELSS SIP also counts toward 80C in the old regime (each instalment has a 3-year lock-in). "
               "Equity gains above Rs 1.25 lakh a year are taxed at 12.5% when you sell.")

def page_chat():
    page_head("page_chat")
    if TEAM:
        mode = st.radio("Assistant", ["baseline", "claude"], horizontal=True,
                        help="baseline runs offline; claude needs `ant auth login` or ANTHROPIC_API_KEY")
    else:
        mode = os.environ.get("ITR_COPILOT_MODE") or ("claude" if os.environ.get("ANTHROPIC_API_KEY") else "baseline")
    uc.assistant_flow()
    q = st.text_input("Ask a tax question", "My salary is 18 lakh with 1.5 lakh 80C and 2 lakh home loan interest. Old or new?")
    if st.button("Ask") and q:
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

def page_evals():
  page_head("page_evals")
  if True:
      reports = sorted((ROOT / "evals" / "reports").glob("*.md"))
      if not reports:
          st.write("Run `python -m evals.run_evals` first.")
      for r in reports:
          with st.expander(r.stem, expanded=True):
              st.markdown(r.read_text(encoding="utf-8"))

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
_sections: dict[str, list] = {}
for _key, (_group, _title, _icon, _path) in PAGES.items():
    if _group == "Team only" and not TEAM:
        continue
    _sections.setdefault(_group, []).append(
        st.Page(globals()[_key], title=_title, icon=_icon, default=_key == "page_calc",
                **({} if _key == "page_calc" else {"url_path": _path})))
st.navigation(_sections, expanded=True).run()
st.html('<div class="disclaimer">An estimate to guide you, not tax advice. Rules for FY 2025-26 (AY 2026-27). '
            'Check with a CA for notices, NRI status or business income.</div>')
