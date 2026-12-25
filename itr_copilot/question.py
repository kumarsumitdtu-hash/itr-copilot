"""Read a typed tax question without a model: amounts, what each amount is, dates and age.

The offline assistant uses this. The rule it follows is that an amount counts only when the words
around it say what it is. Anything else is returned in `unclear`, so the assistant can say what it
could not place instead of quietly computing with the wrong figure.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DATES = [
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b"), "dmy"),
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MON},?\s+(\d{{4}})\b", re.I), "dmy"),
    (re.compile(rf"\b{_MON}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.I), "mdy"),
]

# A rupee amount. Not matched: percentages, "2025-26", section numbers ("80C"), counts of months or units.
_MONEY = re.compile(
    r"(?<![\w.,/(-])(rs\.?|inr|₹)?\s*(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|lpa|l|crores?|cr|thousand|k)?"
    r"(?!\w|[.,]\d|[-/]\d|\s*(?:%|percent|per cent|months?\b|years?\b|yrs?\b|days?\b|units?\b|shares?\b))", re.I)
_UNIT = {"l": 1e5, "c": 1e7, "k": 1e3, "t": 1e3}
_MONTHLY_AFTER = re.compile(r"^\s*(?:rupees\s*)?(?:a|per|every|each|/|in hand per)?\s*(?:month\b|monthly\b|pm\b|p\.m\.)", re.I)

# What an amount can be. The first pattern that matches a stretch of text wins.
_LABELS = [
    ("ignore", r"\btds\b|tax deducted|advance tax|\brefund\b|self[- ]assessment"),
    ("employer_nps_80ccd_2", r"employer(?:'s|s)?\s+(?:contribution\s+(?:to|of)\s+)?nps|80ccd\s*\(2\)|nps\s+(?:from|by)\s+(?:my\s+)?employer"),
    ("sec_80ccd_1b", r"80ccd\s*\(1b\)|\bnps\b"),
    ("sec_80d_parents", r"parents?(?:'s?|s')?\s+(?:health|medical|insurance|80d|mediclaim|premium)[a-z ]*"
                        r"|(?:80d|insurance|mediclaim|premium)\s+(?:for|of)\s+(?:my\s+)?(?:\w+\s+)?parents"),
    ("sec_80d_self", r"\b80d\b|health insurance|medical insurance|mediclaim"),
    ("sec_80c", r"\b80c\b|\bppf\b|\bepf\b|\belss\b|life insurance|\blic\b|tuition fee|home loan principal"),
    ("home_loan_interest", r"(?:home|housing)[- ]loan interest|interest (?:on|of|for) (?:my |the |a )?(?:home|housing)[- ]loan|24\(b\)"),
    ("unclear", r"(?:home|housing)[- ]loan|\bemi\b|\bdebt\b|\bgold\b|property|\bcrypto|\bbonus\b"),
    ("hra_exemption", r"\bhra exempt\w*|exempt hra|hra exemption"),
    ("unclear", r"\bhra\b|\brent\w*"),
    ("professional_tax", r"professional tax"),
    ("savings_interest", r"savings?(?: account| bank)? interest|interest (?:on|from) (?:my )?savings"),
    ("stcg_111a", r"\bstcg\b|short[- ]term (?:capital )?gains?"),
    ("ltcg_112a", r"\bltcg\b|long[- ]term (?:capital )?gains?"),
    ("gain", r"\bgains?\b|\bprofits?\b"),
    ("unclear", r"\bloss(?:es)?\b|\blost\b|\bturnover\b"),
    ("other_income", r"\bfd\b(?: interest)?|fixed deposit interest|\binterest\b|\bdividends?\b|other income|"
                     r"(?:freelanc|consult)\w*(?: income| fees| earnings)?|business income"),
    ("salary", r"\bsalar\w+|\bctc\b|\bpackage\b|\bpension\b|\bearn\w*|\bincome\b|\bi (?:make|get|draw)\b|\bwages?\b|\blpa\b"),
]
_LABEL_RE = [(name, re.compile(p, re.I)) for name, p in _LABELS]
_CLAUSE = re.compile(r",(?!\d)|;|\?|\n|\.\s|\band\b|\bwith\b|\bplus\b|\bbut\b|\balso\b", re.I)
ADDABLE = {"sec_80c", "other_income", "sec_80d_self", "savings_interest", "ltcg_112a", "stcg_111a"}


@dataclass
class Money:
    value: float
    start: int
    end: int
    monthly: bool = False


@dataclass
class Figures:
    profile: dict = field(default_factory=dict)   # TaxProfile fields, yearly rupees
    unclear: list[float] = field(default_factory=list)
    assumed: list[str] = field(default_factory=list)


def find_dates(text: str) -> list[tuple[date, int, int]]:
    out = []
    for rx, order in _DATES:
        for m in rx.finditer(text):
            a, b, c = m.groups()
            y, mo, d = {"ymd": (a, b, c), "dmy": (c, b, a), "mdy": (c, a, b)}[order]
            mo = _MONTHS.index(mo[:3].lower()) + 1 if mo[0].isalpha() else int(mo)
            try:
                out.append((date(int(y), mo, int(d)), m.start(), m.end()))
            except ValueError:
                continue
    return sorted(out, key=lambda x: x[1])


def find_money(text: str) -> list[Money]:
    for _, a, b in find_dates(text):   # blank out dates so their digits are never read as rupees
        text = text[:a] + " " * (b - a) + text[b:]
    out = []
    for m in _MONEY.finditer(text):
        sign, num, unit = m.groups()
        v = float(num.replace(",", ""))
        if unit:
            v *= _UNIT[unit[0].lower()]
        elif not sign and (v < 1_000 or ("," not in num and 1900 <= v <= 2100)):
            continue
        before = text[max(0, m.start() - 30):m.start()].lower()
        monthly = bool(_MONTHLY_AFTER.match(text[m.end():])) or bool(re.search(r"\bmonthly\b[^,.;]*$", before))
        out.append(Money(round(v, 2), m.start(2), m.end(), monthly))
    return out


def find_age(text: str) -> int | None:
    low = text.lower()
    m = re.search(r"\b(?:i'?m|i am|aged?(?: is)?|my age is)\s+(\d{2})\b(?!\s*(?:lakh|lac|l\b|k\b|%|,\d))", low) or \
        re.search(r"\b(\d{2})[- ]years?[- ]old\b", low)
    if m and 18 <= int(m.group(1)) <= 100:
        return int(m.group(1))
    if re.search(r"\b(?:i'?m|i am|as) an? (?:super )?senior", low):
        return 80 if "super senior" in low else 60
    return None


def _labels_in(clause: str) -> list[tuple[str, int, int]]:
    found, taken = [], [False] * len(clause)
    for name, rx in _LABEL_RE:
        for m in rx.finditer(clause):
            if not any(taken[m.start():m.end()]):
                found.append((name, m.start(), m.end()))
                taken[m.start():m.end()] = [True] * (m.end() - m.start())
    return found


def _held_long(low: str) -> bool | None:
    """Were the shares held over 12 months, if the question says so?"""
    m = re.search(r"(\d+(?:\.\d+)?)\s*(year|yr|month)", low)
    if m and re.search(r"held|hold|after|for \d|ago", low):
        months = float(m.group(1)) * (1 if m.group(2) == "month" else 12)
        return months > 12
    if "within a year" in low:
        return False
    return None


def read_figures(text: str) -> Figures:
    """Work out which profile field each rupee amount belongs to."""
    out, low = Figures(), text.lower()
    amounts = find_money(text)
    cuts = [0] + [x for m in _CLAUSE.finditer(text) for x in (m.start(), m.end())] + [len(text)]
    clauses = [(cuts[i], cuts[i + 1]) for i in range(0, len(cuts) - 1, 2)]
    equity = bool(re.search(r"equity|shares?\b|stocks?\b|elss|index fund", low))
    for a, b in clauses:
        here = [m for m in amounts if a <= m.start < b]
        if not here:
            continue
        labels = _labels_in(text[a:b])
        # Nearest pairs first, each label used once. On a tie ("salary 15 lakh 80C 1.5 lakh") follow the
        # clause's own order: label then amount, or amount then label.
        label_first = bool(labels) and min(ls for _, ls, _ in labels) < here[0].start - a
        pairs = sorted((max(m.start - a - le, ls - (m.end - a), 0), (ls < m.start - a) != label_first, i, j)
                       for i, m in enumerate(here) for j, (_, ls, le) in enumerate(labels))
        chosen: dict[int, str] = {}
        used = set()
        for _, _, i, j in pairs:
            if i not in chosen and j not in used:
                chosen[i] = labels[j][0]
                used.add(j)
        for i, m in enumerate(here):
            name = chosen.get(i, "")
            value = m.value * 12 if m.monthly else m.value
            if name == "ignore":
                continue
            if name == "gain":
                held = _held_long(low)
                name = "unclear" if held is None or not equity else ("ltcg_112a" if held else "stcg_111a")
            if name in ("", "unclear") or (name in out.profile and name not in ADDABLE):
                out.unclear.append(m.value)
                continue
            if name == "salary" and not re.search(r"salar|ctc|package|pension|wage|lpa", low):
                out.assumed.append("I treated your income as salary")
            if name == "other_income" and re.search(r"freelanc|consult|business", text[a:b], re.I):
                out.assumed.append("I treated the freelance or business figure as profit after expenses")
            out.profile[name] = out.profile.get(name, 0) + value
    # "15 lakh. Old or new?": a single bare amount can only be the income.
    if len(amounts) == 1 and out.unclear and not out.profile and not _labels_in(text):
        out.profile["salary"] = amounts[0].value * (12 if amounts[0].monthly else 1)
        out.unclear = []
        out.assumed.append("I treated the amount as your yearly salary")
    age = find_age(text)
    if age:
        out.profile["age"] = age
    if "sec_80d_parents" in out.profile and re.search(r"parents?[^.?]*\b(?:senior|6\d|7\d|8\d)\b|senior[^.?]*parents?", low):
        out.profile["parents_senior"] = True
    return out


def read_sale(text: str) -> dict | None:
    """One sale: buy and sell dates and amounts, or None when any of them is missing."""
    low = text.lower()
    dates = find_dates(text)
    if len(dates) < 2:
        return None
    buy = re.search(r"\b(?:bought|purchased|invested|buy)\b", low)
    sell = re.search(r"\b(?:sold on|sold them|and sold|sold it|redeemed|sold)\b(?!\s+shares\s+i\s+bought)", low)
    d1, d2 = sorted(x[0] for x in dates[:2])
    out = {"buy_date": d1, "sell_date": d2}
    amounts = find_money(text)
    for m in amounts:
        before = low[:m.start]
        word = re.findall(r"\b(bought|purchased|invested|cost|sold|redeemed|received|got|profit|gain|loss)\b", before)
        if not word:
            continue
        key = {"bought": "buy_value", "purchased": "buy_value", "invested": "buy_value", "cost": "buy_value",
               "profit": "gain", "gain": "gain", "loss": "loss"}.get(word[-1], "sell_value")
        out.setdefault(key, m.value)
    if "buy_value" in out and "sell_value" not in out:
        if "gain" in out:
            out["sell_value"] = out["buy_value"] + out["gain"]
        elif "loss" in out:
            out["sell_value"] = out["buy_value"] - out["loss"]
    if not buy or not sell or "buy_value" not in out or "sell_value" not in out:
        return None
    return {k: out[k] for k in ("buy_date", "sell_date", "buy_value", "sell_value")}


def read_sip(text: str) -> dict:
    rate = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent|per cent)", text, re.I)
    years = re.search(r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\b", text, re.I)
    money = find_money(text)
    monthly = next((m for m in money if m.monthly), money[0] if len(money) == 1 else None)
    return {"monthly": monthly.value if monthly else None,
            "annual_return_pct": float(rate.group(1)) if rate else None,
            "years": float(years.group(1)) if years else None}
