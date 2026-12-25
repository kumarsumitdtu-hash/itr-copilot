"""A personal tax calendar: what is due, by when, and roughly how much.

Dates follow the rules the rest of the app uses (AY 2026-27 for FY 2025-26, advance tax for
FY 2026-27). The government can extend a date by notification, so the page tells people to
check the portal. Nothing here sends reminders: it gives a list and an .ics file the user
adds to their own calendar app.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date, timedelta
from hashlib import sha1

from .summary import _inr

ADVANCE_DATES = [(date(2026, 6, 15), 15), (date(2026, 9, 15), 45), (date(2026, 12, 15), 75), (date(2027, 3, 15), 100)]
SOON_DAYS = 30


@dataclass
class Event:
    when: date
    title: str
    detail: str
    kind: str                 # filing | tax | invest
    amount: int | None = None
    status: str = ""          # past | today | soon | later
    days: int = 0
    assumed: bool = False     # date assumed to repeat from this year; confirm when notified

    def to_dict(self) -> dict:
        d = asdict(self)
        d["when"] = self.when.isoformat()
        return d


def build_calendar(today: date, *, tax_after_tds: float = 0, age: int = 30, has_business_income: bool = False,
                   filed_ay_2026_27: bool = False) -> list[Event]:
    """Events from a year back to about a year ahead, sorted by date, each marked past / soon / later."""
    ev: list[Event] = []
    due = date(2026, 8, 31) if has_business_income else date(2026, 7, 31)
    ev.append(Event(due, "ITR due date, AY 2026-27", "Last day to file on time for FY 2025-26 "
                    + ("(business income, no audit)." if has_business_income else "(salary and other non-audit income)."),
                    "filing"))
    if not filed_ay_2026_27:
        ev.append(Event(date(2026, 12, 31), "Last day for a belated return, AY 2026-27",
                        "After the due date you pay a late fee (234F) and interest (234A). After this date only an "
                        "updated return (ITR-U) is possible, and it cannot claim a refund.", "filing"))
    ev.append(Event(date(2027, 3, 31), "Last day to revise your AY 2026-27 return",
                    "If you filed with a mistake, a revised return fixes it up to this date. From 1 January 2027 it costs a "
                    "Section 234-I fee of Rs 1,000 (income up to Rs 5 lakh) or Rs 5,000.", "filing"))

    needs_advance = tax_after_tds >= 10_000 and age < 60
    if needs_advance:
        prev = 0
        for d, pct in ADVANCE_DATES:
            step = round(tax_after_tds * (pct - prev) / 100)
            ev.append(Event(d, f"Advance tax: {pct}% of the year's tax paid by now",
                            f"Cumulative {pct}% of an estimated tax after TDS of {_inr(tax_after_tds)}. "
                            f"This instalment is about {_inr(step)}. Interest under 234B/234C applies if you fall short.",
                            "tax", amount=step))
            prev = pct
    ev.append(Event(date(2027, 3, 31), "Financial year ends: last day to act for FY 2026-27",
                    "Invest for 80C, 80D and NPS (old regime), book tax-loss and tax-gain harvesting, and pay any "
                    "remaining advance tax. Sales and investments after this date count for next year.", "invest"))
    ev.append(Event(date(2027, 6, 15), "Form 16 from your employer", "Employers must issue Form 16 by this date. Check "
                    "it against your AIS before filing.", "filing", assumed=True))
    ev.append(Event(date(2027, 7, 31), "ITR due date, AY 2027-28", "Expected to stay 31 July for salaried filers. "
                    "Confirm when the department notifies it.", "filing", assumed=True))

    for e in ev:
        e.days = (e.when - today).days
        e.status = "past" if e.days < 0 else ("today" if e.days == 0 else ("soon" if e.days <= SOON_DAYS else "later"))
    return sorted(ev, key=lambda e: (e.when, e.title))


def next_up(events: list[Event], n: int = 3) -> list[Event]:
    return [e for e in events if e.status in ("today", "soon", "later")][:n]


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def to_ics(events: list[Event], include_past: bool = False) -> str:
    """An iCalendar file: one all-day event per deadline, with alerts 7 days and 1 day before."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ITR Copilot//Tax calendar//EN", "CALSCALE:GREGORIAN"]
    for e in events:
        if e.status == "past" and not include_past:
            continue
        uid = sha1(f"{e.when}{e.title}".encode()).hexdigest()[:16] + "@itr-copilot"
        end = e.when + timedelta(days=1)
        lines += ["BEGIN:VEVENT", f"UID:{uid}", "DTSTAMP:20260101T000000Z",
                  f"DTSTART;VALUE=DATE:{e.when:%Y%m%d}", f"DTEND;VALUE=DATE:{end:%Y%m%d}",
                  f"SUMMARY:{_esc(e.title)}", f"DESCRIPTION:{_esc(e.detail + ' Check the income tax portal for any extension.')}"]
        for days, label in ((7, "in 7 days"), (1, "tomorrow")):
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(e.title + ' ' + label)}",
                      f"TRIGGER:-P{days}D", "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
