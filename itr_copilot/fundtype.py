"""Guess a mutual fund's tax type from its name.

Statements list scheme names, not tax categories, and debt, gold and international funds are
taxed differently from equity funds. The guess is only a starting point: the app shows it next
to each fund so the user can correct it before anything is calculated.
"""

from __future__ import annotations

import re

from .markets import EQUITY_112A

# First match wins, so the exceptions come before the words they contain.
_RULES = [
    ("equity_fund", r"arbitrage|equity savings|aggressive hybrid|tax ?saver|elss"),
    ("gold_intl_fund", r"\bgold\b|\bsilver\b|nasdaq|nyse|s&p 500|hang seng|\bus\b|u\.s\.|international|overseas|"
                       r"global|world|greater china|emerging markets|asean|japan|europe"),
    ("debt_fund", r"liquid|overnight|money market|\bgilt|bond|\bdebt\b|duration|credit risk|banking (?:and|&) psu|"
                  r"floater|floating rate|\bincome\b|treasury|\bsavings\b|fixed maturity|\bfmp\b|g-?sec|\bsdl\b|"
                  r"target maturity|cash management|conservative hybrid|short term|ultra short|low duration"),
    ("hybrid_fund", r"hybrid|balanced advantage|multi[- ]asset|dynamic asset|balanced"),
]


def guess_fund_type(name: str) -> str:
    """One of the keys of markets.ASSETS. Names that give no clue are treated as equity funds."""
    low = name.lower()
    for asset, pattern in _RULES:
        if re.search(pattern, low):
            return asset
    return "equity_fund"


def is_equity(asset: str) -> bool:
    """Taxed under Sections 111A / 112A, so it belongs in the harvesting plan."""
    return asset in EQUITY_112A
