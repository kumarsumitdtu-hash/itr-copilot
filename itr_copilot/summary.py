"""A one-card summary of the user's tax year, built from numbers the engines already computed."""

from __future__ import annotations

from html import escape

from .tax_engine import TaxProfile
from .tools import tax_due_or_refund


def _inr(x: float) -> str:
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


def year_end_summary(p: TaxProfile, cmp: dict, tds: float, advance_paid: float = 0,
                     harvest_saving: float | None = None, fy_label: str = "FY 2025-26") -> dict:
    reg = cmp["recommended"]
    res = cmp[reg]
    due = tax_due_or_refund(p, reg, tds, advance_paid)
    tiles = [
        ("Income", _inr(res["gross_total_income"])),
        (f"Tax, {reg} regime", _inr(res["total_tax"])),
        ("Effective rate", f"{res['effective_rate']}%"),
        ("Saved by the better regime", _inr(cmp["savings"])),
        ("Tax already paid (TDS + advance)", _inr(due["taxes_paid"])),
        ("Refund expected" if due["refund"] or not due["payable"] else "Still to pay",
         _inr(due["refund"] if due["refund"] or not due["payable"] else due["payable"])),
    ]
    if harvest_saving is not None and harvest_saving > 0:
        tiles.append(("Possible saving from harvesting", _inr(harvest_saving)))
    lines = [f"My tax year, {fy_label} (estimate from ITR Copilot)"] + [f"{a}: {b}" for a, b in tiles]
    return {"fy": fy_label, "regime": reg, "tiles": tiles, "due": due, "text": "\n".join(lines)}


def to_html(s: dict) -> str:
    """A standalone HTML page with inline styles, safe to download and open anywhere."""
    cells = "".join(f'<div class="t"><span>{escape(a)}</span><b>{escape(b)}</b></div>' for a, b in s["tiles"])
    return ("<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><title>My tax year</title>"
            "<style>body{font-family:system-ui,sans-serif;background:#f0fdfa;margin:0;padding:24px;color:#0f172a}"
            ".c{max-width:640px;margin:auto;background:#fff;border:1px solid #e2e8f0;border-radius:18px;padding:24px}"
            "h1{margin:0 0 4px;font-size:1.4rem}p{margin:0 0 16px;color:#475569;font-size:.9rem}"
            ".g{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}"
            ".t{border:1px solid #e2e8f0;border-radius:12px;padding:10px 12px;display:flex;flex-direction:column;gap:2px}"
            ".t span{color:#475569;font-size:.78rem}.t b{font-size:1.1rem}"
            ".f{margin-top:16px;color:#475569;font-size:.78rem}</style>"
            f"<div class=\"c\"><h1>My tax year, {escape(s['fy'])}</h1><p>Estimate from ITR Copilot. Not tax advice.</p>"
            f"<div class=\"g\">{cells}</div><div class=\"f\">Rules for {escape(s['fy'])}. Check with a CA for notices, "
            "NRI status or business income.</div></div></html>")
