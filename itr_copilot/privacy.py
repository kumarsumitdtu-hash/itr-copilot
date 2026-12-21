"""Strip personal identifiers from free text before it leaves the app.

Used on the question box of the assistant. In the default offline mode nothing
leaves the app at all; when a Claude API key is configured, the question text is
sent to the Anthropic API, so identifiers are replaced first.

What it catches (pattern based, so it can miss odd formats and it can over-match a
long number that is not an identifier):
  PAN       five letters, four digits, one letter       ABCDE1234F
  Aadhaar   twelve digits, optionally in groups of four  2345 6789 0123
  Mobile    ten digits starting 6-9, optional +91/0      +91 98765 43210
  Email     name@domain
It does not try to catch names, addresses or bank account numbers. The app tells
people not to type those.
"""

from __future__ import annotations

import re

PATTERNS = {
    "PAN": re.compile(r"\b[A-Za-z]{5}[0-9]{4}[A-Za-z]\b"),
    "Aadhaar": re.compile(r"(?<![\d])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![\d])"),
    "mobile number": re.compile(r"(?<![\d])(?:\+?91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?![\d])"),
    "email": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
}
ORDER = ["email", "Aadhaar", "mobile number", "PAN"]  # longest, most specific first


def redact(text: str) -> tuple[str, dict[str, int]]:
    """Return (text with identifiers replaced by [PAN], [Aadhaar], ..., counts by kind)."""
    found: dict[str, int] = {}
    for kind in ORDER:
        text, n = PATTERNS[kind].subn(f"[{kind}]", text)
        if n:
            found[kind] = n
    return text, found
