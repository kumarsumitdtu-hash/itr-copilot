"""PDF versions of the app's results, built locally with reportlab (no external service).

A report is a title, a subtitle and a list of blocks:
    ("h", text)                       heading
    ("p", text)                       paragraph
    ("kv", [(label, value), ...])     two-column facts
    ("table", header, rows)           small table
    ("bullets", [text, ...])          bullet list
Builders below turn each page's engine output into blocks, so a PDF always shows the same numbers
as the screen. Text is English; fonts are the PDF standard set, so amounts use "Rs".
"""

from __future__ import annotations

import io
from datetime import date
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .summary import _inr

TEAL, INK, MUTED, LINE = colors.HexColor("#0f766e"), colors.HexColor("#0f172a"), colors.HexColor("#475569"), colors.HexColor("#e2e8f0")
DISCLAIMER = ("An estimate to guide you, not tax advice. Rules for FY 2025-26 (AY 2026-27). Check with a CA for "
              "notices, NRI status or business income.")


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName="Helvetica-Bold", fontSize=20, textColor=INK, alignment=0, spaceAfter=2),
        "sub": ParagraphStyle("s", parent=base["Normal"], fontSize=9.5, textColor=MUTED, spaceAfter=10),
        "h": ParagraphStyle("h", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=12, textColor=TEAL, spaceBefore=12, spaceAfter=4),
        "p": ParagraphStyle("p", parent=base["Normal"], fontSize=9.5, leading=13.5, textColor=INK),
        "cell": ParagraphStyle("c", parent=base["Normal"], fontSize=9, leading=12, textColor=INK),
        "cellb": ParagraphStyle("cb", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=INK),
        "head": ParagraphStyle("hd", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=colors.white),
    }


def _p(text, style):
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


def build_pdf(title: str, subtitle: str, blocks: list) -> bytes:
    st = _styles()
    buf = io.BytesIO()

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 13 * mm, "ITR Copilot  |  An estimate to guide you, not tax advice.")
        canvas.drawString(18 * mm, 9.5 * mm, "Rules for FY 2025-26 (AY 2026-27). Check with a CA for notices, NRI status or business income.")
        canvas.drawRightString(A4[0] - 18 * mm, 13 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
                            title=title, author="ITR Copilot", subject=subtitle)
    width = A4[0] - 36 * mm
    flow = [_p(title, st["title"]), _p(subtitle, st["sub"])]
    for blk in blocks:
        kind = blk[0]
        if kind == "h":
            flow.append(_p(blk[1], st["h"]))
        elif kind == "p":
            flow += [_p(blk[1], st["p"]), Spacer(1, 4)]
        elif kind == "bullets":
            flow.append(ListFlowable([ListItem(_p(b, st["p"]), leftIndent=12) for b in blk[1]], bulletType="bullet",
                                     bulletFontSize=7, leftIndent=12))
        elif kind == "kv":
            t = Table([[_p(a, st["cell"]), _p(b, st["cellb"])] for a, b in blk[1]], colWidths=[width * 0.6, width * 0.4])
            t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
            flow.append(t)
        elif kind == "table":
            head, rows = blk[1], blk[2]
            data = [[_p(h, st["head"]) for h in head]] + [[_p(c, st["cell"]) for c in r] for r in rows]
            t = Table(data, colWidths=[width / len(head)] * len(head), repeatRows=1)
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), TEAL), ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 4),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
            flow.append(t)
    doc.build(flow, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def _stamp() -> str:
    return f"Generated on {date.today():%d %b %Y}"


def _explain_blocks(expl: dict) -> list:
    out = [("h", "Why this number")]
    out += [("p", f"{i}. {t}: {x}") for i, (t, x) in enumerate(expl["steps"], 1)]
    if expl["what_changes"]:
        out += [("h", "What would change it"), ("bullets", expl["what_changes"])]
    if expl["rules"]:
        out += [("h", "Rules used and when they took effect"), ("bullets", [f"{a} ({b})" for a, b in expl["rules"]])]
    return out


# ---- one builder per page ---------------------------------------------------

def regime_pdf(p, cmp: dict, due: dict, expl: dict) -> bytes:
    rows = [("Gross income", "gross_total_income"), ("Total deductions", "total_deductions"), ("Taxable income", "taxable_income"),
            ("Tax on slab income", "slab_tax"), ("Section 87A rebate", "rebate_87a"), ("Marginal relief above Rs 12 lakh", "marginal_relief"),
            ("Basic exemption used against gains", "basic_exemption_against_gains"), ("Tax on capital gains", "capital_gains_tax"),
            ("Surcharge", "surcharge"), ("Cess (4%)", "cess"), ("Total tax", "total_tax")]
    tbl = [(lbl, _inr(cmp["old"][k]), _inr(cmp["new"][k])) for lbl, k in rows]
    reg = cmp["recommended"]
    blocks = [("h", "Your inputs"),
              ("kv", [("Gross salary", _inr(p.salary)), ("Age", str(p.age)), ("Interest and other income", _inr(p.other_income)),
                      ("HRA exemption", _inr(p.hra_exemption)), ("80C", _inr(p.sec_80c)), ("80D (self)", _inr(p.sec_80d_self)),
                      ("Home loan interest 24(b)", _inr(p.home_loan_interest)), ("Own NPS 80CCD(1B)", _inr(p.sec_80ccd_1b)),
                      ("Equity LTCG (112A)", _inr(p.ltcg_112a)),
                      *((lbl, _inr(v)) for lbl, v in (
                          ("Equity STCG (111A)", p.stcg_111a), ("80D (parents)", p.sec_80d_parents),
                          ("Employer NPS 80CCD(2)", p.employer_nps_80ccd_2), ("Professional tax", p.professional_tax)) if v)]),
              ("h", "Old regime and new regime"), ("table", ["", "Old regime", "New regime"], tbl),
              ("p", f"The {reg} regime is cheaper for these inputs, saving {_inr(cmp['savings'])}."),
              ("h", "Refund or tax to pay"),
              ("kv", [("Tax under the " + due["regime"] + " regime", _inr(due["total_tax"])), ("Taxes already paid", _inr(due["taxes_paid"])),
                      ("Refund expected" if due["refund"] or not due["payable"] else "Still to pay",
                       _inr(due["refund"] if due["refund"] or not due["payable"] else due["payable"]))])]
    blocks += _explain_blocks(expl)
    return build_pdf("Regime comparison and refund", f"FY 2025-26 (AY 2026-27). {_stamp()}", blocks)


def gains_pdf(title: str, inputs: list[tuple[str, str]], results: list[tuple[str, str]], expl: dict, notes: list[str] | None = None) -> bytes:
    blocks = [("h", "What you entered"), ("kv", inputs), ("h", "Result"), ("kv", results)]
    if notes:
        blocks.append(("bullets", notes))
    blocks += _explain_blocks(expl)
    return build_pdf(title, _stamp(), blocks)


def harvest_pdf(lots: list, navs: dict, plan, saving: float, days: int, fy_end: date) -> bytes:
    lot_rows = [(l.fund, f"{l.units:,.3f}", f"{l.buy_date:%d %b %Y}", f"Rs {l.buy_nav:,.2f}", f"Rs {navs.get(l.fund, 0):,.2f}",
                 _inr((navs.get(l.fund, 0) - l.buy_nav) * l.units)) for l in lots]
    blocks = [("kv", [("Tax on gains now (incl. 4% cess)", _inr(plan.tax_before * 1.04)),
                      ("Tax after harvesting (incl. 4% cess)", _inr(plan.tax_after * 1.04)),
                      ("Estimated saving", _inr(saving)), ("Days to 31 March", f"{days}"),
                      ("LTCG exemption left", _inr(plan.exemption_headroom))]),
              ("h", "Your lots"), ("table", ["Fund", "Units", "Bought on", "Buy NAV", "Today's NAV", "Unrealised gain"], lot_rows)]
    if plan.loss_harvest:
        blocks += [("h", "Book these losses"), ("table", ["Fund", "Units to sell", "Loss booked", "Type"],
                   [(h["fund"], f"{h['units']:,}", _inr(h["loss"]), "short-term" if h["short_term"] else "long-term") for h in plan.loss_harvest])]
    if plan.gain_harvest:
        blocks += [("h", "Book these long-term gains tax-free, then reinvest"),
                   ("table", ["Fund", "Units to sell", "Gain booked", "Sale value"],
                    [(g["fund"], f"{g['units']:,}", _inr(g["ltcg_booked"]), _inr(g["value"])) for g in plan.gain_harvest])]
    blocks += [("h", "Notes"), ("bullets", plan.notes + ["The estimate assumes today's NAVs shown above and the lots as entered."])]
    return build_pdf("Mutual fund tax harvesting plan", f"Before 31 March {fy_end.year}. {_stamp()}", blocks)


def prefiling_pdf(res: dict) -> bytes:
    rk = res["ais"]
    blocks = [("kv", [("Readiness score", f"{res['score']} / 100"), ("Verdict", res["grade"]),
                      ("Notice risk from AIS mismatches", rk["risk"].capitalize()),
                      ("Income AIS shows that the return does not", _inr(rk["unreported_income"]))])]
    if res["issues"]:
        blocks.append(("h", "Fix these first"))
        blocks += [("p", f"{i}. {x['title']} (+{x['points']} points)\nWhy: {x['why']}\nFix: {x['fix']}") for i, x in enumerate(res["issues"], 1)]
    else:
        blocks.append(("p", "Nothing to fix on these inputs."))
    blocks += [("p", rk["note"] + " " + res["note"])]
    return build_pdf("Pre-filing check", _stamp(), blocks)


def calendar_pdf(events: list) -> bytes:
    rows = [(f"{e.when:%d %b %Y}", e.title, e.detail + (" (date assumed to repeat)" if e.assumed else ""),
             "Passed" if e.status == "past" else ("Today" if e.status == "today" else f"in {e.days} days")) for e in events]
    return build_pdf("Tax calendar", f"{_stamp()}. Due dates can be extended by notification: check the income tax portal.",
                     [("table", ["Date", "What", "Detail", "When"], rows)])


def summary_pdf(s: dict) -> bytes:
    return build_pdf(f"My tax year, {s['fy']}", f"Estimate from ITR Copilot. {_stamp()}",
                     [("kv", s["tiles"]), ("p", "An estimate from your inputs, not tax advice. The card contains your income and tax, so think before sharing it.")])


def itr_pdf(res: dict, answers: list[tuple[str, str]]) -> bytes:
    return build_pdf("Which ITR form?", _stamp(),
                     [("h", "Your answers"), ("kv", answers), ("h", "Result"),
                      ("p", f"File {res['form']}. {res['why']}"),
                      ("p", f"Due date for AY 2026-27: {date.fromisoformat(res['due_date']):%d %B %Y}.")])
