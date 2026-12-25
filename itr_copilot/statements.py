"""Read a mutual-fund transaction statement (CSV or pasted text) into tax lots.

Why: typing lots by hand is the biggest drop-off point in a capital-gains flow.
CAS statements from CAMS / KFintech and broker "tradebook" exports are tables of
dated transactions. This module turns such a table into:

- the units you still hold, as FIFO lots (what the harvesting planner needs);
- the sales already made in the financial year, with cost and gain per leg
  (what the planner needs as "gains already booked");
- warnings for anything it could not read, so nothing is dropped silently.

It reads text only. Nothing is stored or sent anywhere.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from .fundtype import guess_fund_type, is_equity
from .portfolio import Lot, Realised, GRANDFATHER_DATE, cost_basis, is_long_term

BUY_WORDS = ("purchase", "buy", "sip", "switch in", "switch-in", "switchin", "reinvest", "bonus",
             "systematic investment", "additional purchase", "new purchase", "nfo", "allotment")
SELL_WORDS = ("redemption", "redeem", "sell", "sale", "switch out", "switch-out", "switchout", "swp",
              "systematic withdrawal")
# A failed or cancelled payment. It undoes an earlier row, so it is never a purchase or a sale itself.
REVERSAL = re.compile(r"reject|revers(?:al|ed)|dishono|bounced?|cancel|failed", re.I)
REVERSAL_WINDOW_DAYS = 15
SKIP_WORDS = ("dividend payout", "stamp duty", "stt", "tds", "cheque", "address", "nominee", "segregat")

HEADER_ALIASES = {
    "date": ("date", "trade date", "transaction date", "txn date", "nav date", "order date"),
    "fund": ("fund", "scheme", "scheme name", "fund name", "security", "instrument", "symbol"),
    "type": ("type", "transaction", "transaction type", "txn type", "trade type", "narration", "description",
             "buy/sell", "side"),
    "units": ("units", "quantity", "qty", "unit balance", "no. of units"),
    "nav": ("nav", "price", "rate", "nav/price", "purchase price", "unit price", "buy price", "buy nav"),
    "amount": ("amount", "value", "amount (rs)", "amount (inr)", "trade value", "transaction amount"),
    "nav_31jan2018": ("nav_31jan2018", "nav 31 jan 2018", "fmv 31 jan 2018", "nav on 31 jan 2018", "fmv"),
}

DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y", "%d %B %Y",
                "%d/%m/%y", "%d-%b-%y")

SAMPLE_STATEMENT = """date,scheme,transaction,units,nav,nav_31jan2018
2017-06-01,Flexi Cap Fund,Purchase,1200,32.00,38.00
2022-04-01,Flexi Cap Fund,SIP,500,55.00,
2022-05-02,Flexi Cap Fund,SIP,400,54.20,
2023-09-01,Nifty 50 Index,Purchase,800,180.00,
2025-03-10,Nifty 50 Index,Redemption,150,218.40,
2026-03-05,Small Cap Fund,Purchase,2000,130.00,
2026-05-04,Midcap Fund,Purchase,1000,210.00,
2026-08-14,Flexi Cap Fund,Redemption,100,88.50,
2026-10-05,Small Cap Fund,Redemption,1500,168.00,
2026-12-01,Midcap Fund,Redemption,10,172.00,
"""


@dataclass
class StatementResult:
    lots: list[Lot] = field(default_factory=list)
    realised: list[Realised] = field(default_factory=list)          # every sale in the statement
    realised_this_fy: list[Realised] = field(default_factory=list)  # sales inside the current FY
    last_nav: dict[str, float] = field(default_factory=dict)
    fund_types: dict[str, str] = field(default_factory=dict)        # fund -> tax type, guessed from its name
    needs_2018_nav: list[str] = field(default_factory=list)         # funds with pre-Feb-2018 lots
    warnings: list[str] = field(default_factory=list)
    rows_read: int = 0
    rows_used: int = 0
    fy_label: str = ""


# --------------------------------------------------------------------------- #
# Parsing helpers
# --------------------------------------------------------------------------- #

def financial_year(d: date) -> tuple[date, date, str]:
    """Return (start, end, label) of the Indian financial year containing d."""
    start_year = d.year if d.month >= 4 else d.year - 1
    return date(start_year, 4, 1), date(start_year + 1, 3, 31), f"FY {start_year}-{str(start_year + 1)[2:]}"


def parse_date(text: str) -> date | None:
    s = (text or "").strip()
    if not s:
        return None
    s = s.split(" ")[0] if re.match(r"^\d{4}-\d{2}-\d{2}[ T]", s) else s
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_number(text: str) -> float | None:
    s = (text or "").strip()
    if not s or s in ("-", "--", "NA", "N/A"):
        return None
    negative = s.startswith("(") and s.endswith(")")
    s = re.sub(r"(?i)rs\.?|inr|₹|,|\s|\(|\)", "", s)
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if negative else v


def _normalise_header(h: str) -> str:
    return re.sub(r"\s+", " ", h.strip().lower())


def _map_headers(headers: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    norm = [_normalise_header(h) for h in headers]
    for key, aliases in HEADER_ALIASES.items():
        for i, h in enumerate(norm):
            if i not in mapping.values() and h in aliases:
                mapping[key] = i
                break
    return mapping


def _classify_type(text: str) -> str | None:
    t = (text or "").strip().lower()
    if not t:
        return None
    if REVERSAL.search(t):
        return "reversal"
    if any(w in t for w in SKIP_WORDS) and not any(w in t for w in BUY_WORDS + SELL_WORDS):
        return "skip"
    # sell words first: "switch out" contains no buy word, "redemption" no buy word
    if any(w in t for w in SELL_WORDS):
        return "sell"
    if any(w in t for w in BUY_WORDS):
        return "buy"
    return "skip"


def _sniff(text: str) -> csv.Dialect | type[csv.excel]:
    sample = "\n".join(text.strip().splitlines()[:5])
    try:
        return csv.Sniffer().sniff(sample, delimiters=",\t;|")
    except csv.Error:
        return csv.excel


# --------------------------------------------------------------------------- #
# Main entry point
# --------------------------------------------------------------------------- #

def parse_statement(text: str, today: date | None = None) -> StatementResult:
    """Parse a statement and return the holdings and sales it implies."""
    today = today or date.today()
    fy_start, fy_end, fy_label = financial_year(today)
    res = StatementResult(fy_label=fy_label)
    text = (text or "").lstrip("\ufeff").strip()
    if not text:
        res.warnings.append("The statement is empty.")
        return res

    rows = list(csv.reader(io.StringIO(text), _sniff(text)))
    rows = [[c.strip() for c in r] for r in rows if any(c.strip() for c in r)]
    if len(rows) < 2:
        res.warnings.append("Need a header row and at least one transaction row.")
        return res
    cols = _map_headers(rows[0])
    missing = [k for k in ("date", "fund", "units") if k not in cols]
    if missing or ("nav" not in cols and "amount" not in cols):
        need = missing + ([] if ("nav" in cols or "amount" in cols) else ["nav (or amount)"])
        res.warnings.append("Could not find these columns: " + ", ".join(need) +
                            ". Expected headers like date, scheme, transaction, units, nav.")
        return res

    def cell(r: list[str], key: str) -> str:
        i = cols.get(key)
        return r[i] if i is not None and i < len(r) else ""

    txns = []
    reversals = []
    for n, r in enumerate(rows[1:], start=2):
        res.rows_read += 1
        d = parse_date(cell(r, "date"))
        fund = cell(r, "fund")
        units = parse_number(cell(r, "units"))
        nav = parse_number(cell(r, "nav"))
        amount = parse_number(cell(r, "amount"))
        kind = _classify_type(cell(r, "type")) if "type" in cols else "buy"
        if d is None or not fund or units is None:
            res.warnings.append(f"Row {n}: skipped, could not read date, fund or units.")
            continue
        if kind == "skip" or kind is None:
            res.warnings.append(f"Row {n}: skipped '{cell(r, 'type')}' (not a purchase or redemption).")
            continue
        units = abs(units)
        if units == 0:
            continue
        if nav is None and amount is not None:
            nav = abs(amount) / units
        if nav is None or nav <= 0:
            res.warnings.append(f"Row {n}: skipped, no price or amount.")
            continue
        if d > today:
            res.warnings.append(f"Row {n}: skipped, date {d:%d %b %Y} is in the future.")
            continue
        if kind == "reversal":
            reversals.append((d, n, fund, units, cell(r, "type")))
            continue
        n2018 = parse_number(cell(r, "nav_31jan2018"))
        txns.append((d, n, kind, fund, units, nav, n2018 or None))
        res.rows_used += 1
    for d, n, fund, units, label in sorted(reversals):
        match = max((t for t in txns if t[3] == fund and abs(t[4] - units) < 1e-3
                     and 0 <= (d - t[0]).days <= REVERSAL_WINDOW_DAYS), default=None, key=lambda t: (t[0], t[1]))
        if match:
            txns.remove(match)
            res.rows_used -= 1
            res.warnings.append(f"Row {n}: '{label}' cancels row {match[1]} ({match[0]:%d %b %Y}); neither is counted.")
        else:
            res.warnings.append(f"Row {n}: '{label}' is not counted. No matching transaction was found to cancel; "
                                "check this fund's units.")
    # last NAV per fund = price on the latest dated transaction
    latest: dict[str, tuple[date, float]] = {}
    for d, _n, _k, fund, _u, nav, _x in txns:
        if fund not in latest or d >= latest[fund][0]:
            latest[fund] = (d, nav)
    res.last_nav = {f: v[1] for f, v in latest.items()}

    # Buys before sells on the same day, so a same-day switch does not look oversold.
    txns.sort(key=lambda t: (t[0], 0 if t[2] == "buy" else 1, t[1]))
    open_lots: dict[str, list[Lot]] = {}
    missing_2018: set[str] = set()
    for d, n, kind, fund, units, nav, n2018 in txns:
        if kind == "buy":
            open_lots.setdefault(fund, []).append(Lot(fund, units, d, nav, n2018))
            continue
        held = open_lots.get(fund, [])
        available = sum(l.units for l in held)
        sell_units = units
        if units > available + 1e-6:
            res.warnings.append(
                f"Row {n}: {fund} redemption of {units:g} units on {d:%d %b %Y} exceeds the {available:g} units "
                f"found before it. Add earlier purchases (or older statement pages); only {available:g} units counted.")
            sell_units = available
        left = sell_units
        for lot in sorted(held, key=lambda l: l.buy_date):
            if left <= 1e-9:
                break
            take = min(lot.units, left)
            if lot.buy_date < GRANDFATHER_DATE and not lot.nav_31jan2018:
                missing_2018.add(fund)
            res.realised.append(Realised(fund, take, lot.buy_date, d, cost_basis(lot, take, nav), take * nav,
                                         is_long_term(lot.buy_date, d)))
            lot.units -= take
            left -= take
        open_lots[fund] = [l for l in held if l.units > 1e-9]

    res.lots = [l for fund in sorted(open_lots) for l in sorted(open_lots[fund], key=lambda l: l.buy_date)]
    res.realised_this_fy = [r for r in res.realised if fy_start <= r.sell_date <= fy_end]
    set_fund_types(res, {f: guess_fund_type(f) for f in {l.fund for l in res.lots} | {r.fund for r in res.realised}})
    old = {l.fund for l in res.lots if l.buy_date < GRANDFATHER_DATE and not l.nav_31jan2018}
    res.needs_2018_nav = sorted(old | missing_2018)
    if res.needs_2018_nav:
        res.warnings.append(
            "Units bought before 1 Feb 2018 found in: " + ", ".join(res.needs_2018_nav) +
            ". Enter the 31 Jan 2018 NAV for them so grandfathering applies; until then tax is shown on actual cost.")
    return res


def set_fund_types(res: StatementResult, types: dict[str, str]) -> StatementResult:
    """Tag every lot and sale with its fund's tax type (the guess, or the user's correction)."""
    res.fund_types = {**res.fund_types, **types}
    for x in [*res.lots, *res.realised]:
        x.asset = res.fund_types.get(x.fund, x.asset)
    return res


def summarise_result(res: StatementResult) -> dict:
    """Headline numbers for the upload summary card."""
    from .portfolio import summarise
    held_units = sum(l.units for l in res.lots)
    return {
        "funds": len({l.fund for l in res.lots} | {r.fund for r in res.realised}),
        "open_lots": len(res.lots),
        "held_units": round(held_units, 3),
        "sales": len(res.realised),
        "sales_this_fy": len(res.realised_this_fy),
        "fy": res.fy_label,
        "this_fy": summarise([r for r in res.realised_this_fy if is_equity(r.asset)]),
        "cost_of_holdings": round(sum(l.units * l.buy_nav for l in res.lots)),
    }
