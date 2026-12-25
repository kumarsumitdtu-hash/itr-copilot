"""Compliance helpers: AIS reconciliation, notice decoder, Form 16 quick-fill.

Most automated notices to salaried people come from a mismatch between what
the ITR reports and what the department already knows from AIS / Form 26AS
(bank interest, dividends, MF and share sales, rent, TDS). These helpers catch
that before filing, and explain a notice in plain language if one arrives.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# --------------------------------------------------------------------------- #
# AIS reconciliation
# --------------------------------------------------------------------------- #

# key: (label, ITR schedule, how to fix)
AIS_ITEMS = {
    "salary": ("Salary (from employer TDS)", "Schedule Salary",
               "Report gross salary from all employers this year, including a previous job."),
    "savings_interest": ("Savings account interest", "Schedule OS",
                         "Report the gross interest; claim 80TTA/80TTB separately in the old regime."),
    "fd_interest": ("FD / RD interest", "Schedule OS",
                    "Report gross interest on an accrual basis, even if TDS was not deducted."),
    "dividends": ("Dividends", "Schedule OS",
                  "Report the gross dividend before TDS, not the amount credited."),
    "securities_sale": ("Shares and MF sale value", "Schedule CG / 112A",
                        "Report every sale with its cost from your CAS or broker P&L, including SIP redemptions and switches."),
    "rent_received": ("Rent received", "Schedule HP",
                      "Report rent under house property and claim TDS deducted by the tenant."),
    "refund_interest": ("Interest on income-tax refund", "Schedule OS",
                        "Interest received with a refund is taxable in the year received."),
    "tds_credit": ("TDS / TCS credit claimed", "Schedule TDS",
                   "Claim only TDS that appears in Form 26AS / AIS against your PAN."),
}

TOLERANCE = 0.02  # 2% or Rs 1,000, whichever is higher, treated as rounding / timing noise


@dataclass
class AisFlag:
    item: str
    label: str
    ais: float
    itr: float
    gap: float
    severity: str
    schedule: str
    fix: str


def reconcile_ais(ais: dict[str, float], itr: dict[str, float]) -> dict:
    """Compare AIS-reported amounts with what the return reports.

    For income items, under-reporting is the risk (a 143(1)(a) adjustment or a
    notice). For TDS, claiming MORE than AIS shows is the risk.
    """
    flags = []
    for key, (label, schedule, fix) in AIS_ITEMS.items():
        a, r = float(ais.get(key, 0) or 0), float(itr.get(key, 0) or 0)
        if a == 0 and r == 0:
            continue
        gap = (r - a) if key == "tds_credit" else (a - r)  # positive gap = risk
        noise = max(TOLERANCE * a, 1_000)
        if gap <= noise:
            continue
        severity = "high" if gap > 50_000 or key in ("securities_sale", "tds_credit") else "medium"
        flags.append(AisFlag(key, label, a, r, round(gap), severity, schedule, fix))
    flags.sort(key=lambda f: (f.severity != "high", -f.gap))
    unreported = sum(f.gap for f in flags if f.item not in ("tds_credit", "securities_sale"))
    return {
        "flags": [f.__dict__ for f in flags],
        "risk": "high" if any(f.severity == "high" for f in flags) else ("medium" if flags else "low"),
        "unreported_income": round(unreported),
        "likely_notice": ("Section 143(1)(a) adjustment proposal, or a 139(9) defective-return notice for a wrong "
                          "ITR form" if flags else None),
        "note": ("Sale value in AIS is the gross amount received, not the gain. Report each sale in the "
                 "capital gains schedule so the department sees both sale value and cost."),
    }


# --------------------------------------------------------------------------- #
# Notice decoder
# --------------------------------------------------------------------------- #

NOTICES = {
    "143(1)": {
        "name": "Intimation after processing",
        "means": "The Centralised Processing Centre has processed your return. It says whether it is accepted as filed, "
                 "a refund is due, or more tax is payable.",
        "trigger": "Calculation differences, TDS that doesn't match Form 26AS, or interest for short advance tax.",
        "do": "Compare it with your return line by line. If you agree with a demand, pay it. If not, file a rectification "
              "request under Section 154 on the e-filing portal.",
        "urgency": "medium",
    },
    "143(1)(a)": {
        "name": "Proposed adjustment",
        "means": "Before processing, the department proposes to change your income or deductions because of a mismatch.",
        "trigger": "Income in AIS / Form 26AS or Form 16 that is missing from or different in your return.",
        "do": "Respond online by the date given in the communication: agree, or disagree with reasons. If you don't "
              "respond, the adjustment is made.",
        "urgency": "high",
    },
    "139(9)": {
        "name": "Defective return",
        "means": "Your return has an error that stops it being processed.",
        "trigger": "Wrong ITR form, a missing schedule, or incomplete income details.",
        "do": "Fix the defect and resubmit, usually within 15 days. If you don't, the return can be treated as never filed.",
        "urgency": "high",
    },
    "142(1)": {
        "name": "Inquiry",
        "means": "The officer wants documents or explanations before completing your assessment, or asks you to file a "
                 "return you haven't filed.",
        "trigger": "Missing return, or information the department wants to verify.",
        "do": "Reply with the documents asked for, by the date in the notice, through e-Proceedings.",
        "urgency": "high",
    },
    "143(2)": {
        "name": "Scrutiny",
        "means": "Your return has been picked for detailed checking. It does not by itself mean wrongdoing.",
        "trigger": "High-value transactions, large deductions, or mismatches.",
        "do": "Gather proof for income, deductions and exemptions and respond on time. Consider a CA.",
        "urgency": "expert",
    },
    "148": {
        "name": "Income escaping assessment",
        "means": "The department believes some income for an earlier year wasn't taxed and wants to reassess it.",
        "trigger": "Unreported interest, capital gains, dividends or high-value transactions found later.",
        "do": "Check AIS for that year, file the return asked for, and get a CA involved.",
        "urgency": "expert",
    },
    "156": {
        "name": "Demand",
        "means": "Tax, interest or penalty is payable after processing or assessment.",
        "trigger": "Follows a 143(1) or an assessment order.",
        "do": "Pay it, or respond on the portal saying you disagree, with reasons.",
        "urgency": "high",
    },
    "245": {
        "name": "Refund adjustment",
        "means": "The department plans to use your refund to clear a demand from another year.",
        "trigger": "An outstanding demand for an earlier year.",
        "do": "Agree, or disagree with reasons (for example, the demand was already paid or is under appeal) on the portal.",
        "urgency": "medium",
    },
}


def decode_notice(text_or_section: str) -> dict | None:
    """Find the section in a notice's text (or a bare section) and explain it."""
    s = text_or_section.replace(" ", "")
    for key in sorted(NOTICES, key=len, reverse=True):  # match 143(1)(a) before 143(1)
        # Not inside a longer number, amount or date: "Rs 1,56,148" is not Section 148.
        if re.search(r"(?<!\d)(?<!\d[.,/-])" + re.escape(key) + r"(?!\d|[.,/-]\d)", s):
            return {"section": key, **NOTICES[key],
                    "how_to_respond": "Log in to the e-filing portal, open Pending Actions > e-Proceedings, read the "
                                      "notice and upload your reply and documents. Check the notice's DIN on the portal "
                                      "to make sure it's genuine."}
    return None


# --------------------------------------------------------------------------- #
# Form 16 quick-fill
# --------------------------------------------------------------------------- #

# (field, pattern for the line's label). The amount is the LAST number on the line,
# which is how Form 16 lays out its amount column; section numbers like 17(1) are skipped.
_F16_RULES = [
    ("salary", r"section\s*17\s*\(1\)|gross\s+salary"),
    ("hra_exemption", r"10\s*\(13a\)|house\s+rent\s+allowance"),
    ("professional_tax", r"tax\s+on\s+employment|professional\s+tax|16\s*\(iii\)"),
    ("sec_80ccd_1b", r"80ccd\s*\(1b\)"),
    ("sec_80c", r"\b80c\b"),
    ("sec_80d_self", r"\b80d\b"),
    ("tds", r"total\s+tax\s+deducted|tax\s+deducted\s+at\s+source"),
]
_AMOUNT = re.compile(r"(?<![\w(])(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d{3,}(?:\.\d+)?)(?![\w)])")


def parse_form16(text: str) -> dict:
    """Pull key figures out of Form 16 Part B text (copied from the PDF).

    Deterministic, line-by-line, so every figure is traceable to a line. Fields
    not found are left out; the user confirms before anything is filled in.
    """
    out = {}
    for line in text.lower().splitlines():
        m = re.search(r"115bac[^\n]*?\b(yes|no)\b", line)
        if m and "employer_regime" not in out:
            out["employer_regime"] = "old" if m.group(1) == "yes" else "new"
            continue
        amounts = _AMOUNT.findall(line)
        if not amounts:
            continue
        for field, pat in _F16_RULES:
            if field not in out and re.search(pat, line):
                out[field] = float(amounts[-1].replace(",", ""))
                break
    return out


SAMPLE_FORM16 = """PART B (Annexure)
Details of Salary Paid and any other income and tax deducted
Whether opting out of taxation under section 115BAC(1A)?  Yes
1. Gross Salary
(a) Salary as per provisions contained in section 17(1)   15,80,000.00
(d) Total   15,80,000.00
2. Less: Allowances to the extent exempt under section 10
(e) House rent allowance under section 10(13A)   1,44,000.00
4. Less: Deductions under section 16
(c) Tax on employment under section 16(iii)   2,400.00
10. Deductions under Chapter VI-A
(a) Deduction in respect of life insurance premia, contributions to provident fund etc. under section 80C   1,50,000.00
(d) Deduction in respect of contribution by taxpayer to pension scheme under section 80CCD (1B)   50,000.00
(e) Deduction in respect of health insurance premia under section 80D   25,000.00
19. Total tax deducted   1,62,500.00
"""


# --------------------------------------------------------------------------- #
# Pre-filing check: AIS reconciliation + a readiness checklist, one score
# --------------------------------------------------------------------------- #

# key: (checklist statement, points lost if not true, why it matters, what to do)
CHECKLIST = {
    "ais_reviewed": ("I have downloaded and read my AIS and Form 26AS for this year", 15,
                     "Most automated notices come from income the department already sees in AIS.",
                     "Log in to the e-filing portal, open AIS, and download the annual statement before you file."),
    "right_form": ("I have picked the right ITR form for my income", 10,
                   "A wrong form makes the return defective (Section 139(9)), and the return can be treated as never filed.",
                   "Use the 'Which ITR form?' page. Capital gains, foreign assets or more than one house property usually mean ITR-2."),
    "regime_best": ("The regime I am filing in is the cheaper one for my numbers", 10,
                    "Filing in the wrong regime can cost more tax than needed.",
                    "Compare both on the 'Regime and refund' page and pick the cheaper one."),
    "cg_cost": ("I have the purchase cost and date for every share and fund sale (broker P&L or CAS)", 10,
                "AIS shows only the sale value. Without cost and date, gains are guessed and often overstated.",
                "Download the tax P&L from your broker and the CAS from CAMS or KFintech, and fill Schedule CG / 112A from them."),
    "foreign_disclosed": ("Foreign shares, RSUs, ESOPs or foreign bank accounts are reported in Schedule FA", 10,
                          "Not disclosing foreign assets can attract penalties even when no tax is due.",
                          "File ITR-2 or ITR-3 and complete Schedule FA for assets held at any time in the calendar year."),
    "proofs_ready": ("I hold proof for every deduction and exemption I am claiming (HRA, 80C, 80D)", 8,
                     "Claims without proof are the first thing to fail in a query or scrutiny.",
                     "Keep rent receipts, premium receipts and investment statements for at least 6 years."),
    "bank_validated": ("My refund bank account is pre-validated on the e-filing portal", 7,
                       "A refund can only be credited to a validated account that is linked to your PAN.",
                       "Add and validate the account under My Profile before you file."),
    "everify_planned": ("I will e-verify the return within 30 days of filing", 10,
                        "A return that is not e-verified is treated as not filed.",
                        "E-verify with Aadhaar OTP or net banking right after you submit."),
}

# Only ask about these when they apply.
CHECKLIST_NEEDS = {"cg_cost": "has_sales", "foreign_disclosed": "has_foreign"}


def prefiling_check(ais: dict[str, float], itr: dict[str, float], answers: dict[str, bool],
                    has_sales: bool | None = None, has_foreign: bool = False) -> dict:
    """Score how ready a return is to file, 0 to 100, and list what to fix first.

    This is a heuristic checklist, not a prediction of whether a notice will come.
    Each AIS mismatch costs points by severity (25 high, 10 medium, capped at 60);
    each checklist item that does not hold costs its weight.
    """
    rec = reconcile_ais(ais, itr)
    if has_sales is None:
        has_sales = float(ais.get("securities_sale", 0) or 0) > 0
    applies = {"has_sales": has_sales, "has_foreign": has_foreign}
    issues: list[dict] = []

    ais_loss = 0
    for f in rec["flags"]:
        pts = 25 if f["severity"] == "high" else 10
        ais_loss += pts
        issues.append({"source": "AIS", "severity": f["severity"], "points": pts,
                       "title": f"{f['label']}: AIS shows {_rs(f['ais'])}, your return {_rs(f['itr'])}",
                       "why": f"The {_rs(f['gap'])} gap is what the department's system will notice.",
                       "fix": f"{f['fix']} (in {f['schedule']})"})
    ais_loss = min(ais_loss, 60)

    list_loss = 0
    for key, (statement, pts, why, fix) in CHECKLIST.items():
        need = CHECKLIST_NEEDS.get(key)
        if need and not applies[need]:
            continue
        if not answers.get(key, False):
            list_loss += pts
            issues.append({"source": "Checklist", "severity": "high" if pts >= 15 else "medium", "points": pts,
                           "title": f"Not confirmed: {statement[0].lower()}{statement[1:]}",
                           "why": why, "fix": fix})

    score = max(0, 100 - ais_loss - list_loss)
    grade = "Ready to file" if score >= 85 else ("Fix a few things first" if score >= 60 else "Not ready to file")
    issues.sort(key=lambda i: (-i["points"], i["source"] != "AIS"))
    return {"score": score, "grade": grade, "issues": issues, "ais": rec,
            "points_lost": {"ais": ais_loss, "checklist": list_loss},
            "note": "A readiness score from a checklist and your AIS comparison. It is not a prediction of whether you "
                    "will get a notice, and it does not replace checking the return yourself."}


def _rs(x: float) -> str:
    s = str(abs(round(x)))
    if len(s) > 3:
        head, tail, groups = s[:-3], s[-3:], []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return ("-" if x < 0 else "") + "Rs " + s
