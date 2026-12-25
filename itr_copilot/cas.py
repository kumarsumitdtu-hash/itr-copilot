"""Read a mutual-fund Consolidated Account Statement (CAS) PDF into statement rows.

CAMS and KFintech CAS files list each scheme, then dated transactions with four numbers at the
end of the line: amount, units, price (NAV) and unit balance. Redemptions show amount and units in
brackets. This reads that layout (the "detailed" CAS) and hands the rows to `statements.parse_statement`,
which does the FIFO and tax-lot work.

Honest limits: built and tested on a CAS-style PDF generated for this project, not on a corpus of real
statements. Layouts differ by registrar and by year, a scanned PDF has no text to read, and the
"summary" CAS has no transactions. When a PDF can't be read the app says so and offers the CSV route.
The PDF password (usually PAN in capitals plus date of birth) is used once to open the file in memory
and is not stored.
"""

from __future__ import annotations

import csv
import io
import re

from .statements import REVERSAL

TXN = re.compile(r"^(\d{2}-[A-Za-z]{3}-\d{4})\s+(.*)$")
NUM = re.compile(r"^\(?-?[\d,]+\.\d+\)?$")
SCHEME_CODE = re.compile(r"^(?=[A-Z0-9]*\d)[A-Z0-9]{3,12}-(?=[A-Za-z])")
SKIP = ("stamp duty", "stt", "tds", "***", "address", "nominee", "cheque", "dividend payout", "segregat")


class CasError(Exception):
    """A problem the user can act on (wrong password, scanned file, wrong kind of statement)."""


def pdf_to_text(data: bytes, password: str | None = None) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            if not password:
                raise CasError("This PDF is password protected. Enter the password (usually your PAN in capitals "
                               "followed by your date of birth as DDMMYYYY).")
            if not reader.decrypt(password):
                raise CasError("That password did not open the PDF. Check it and try again.")
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except CasError:
        raise
    except (PdfReadError, ValueError, OSError, KeyError) as e:
        raise CasError(f"Could not read this PDF ({type(e).__name__}). Try the CSV route instead.") from e
    if not text.strip():
        raise CasError("This PDF has no readable text. It may be a scan. Try the CSV route instead.")
    return text


def _num(tok: str) -> float:
    neg = tok.startswith("(") or tok.startswith("-")
    v = float(re.sub(r"[(),\-]", "", tok))
    return -v if neg else v


def cas_to_csv(text: str) -> tuple[str, list[str]]:
    """Return (csv text with date,scheme,transaction,units,nav, notes). Raises CasError if nothing found."""
    scheme = ""
    rows, notes = [], []
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if not line:
            continue
        if "ISIN:" in line:
            name = line.split("ISIN:")[0].strip()
            scheme = SCHEME_CODE.sub("", name).strip(" -")
            continue
        m = TXN.match(line)
        if not m or not scheme:
            continue
        date_s, rest = m.groups()
        toks = rest.split(" ")
        tail = []
        while toks and NUM.match(toks[-1]) and len(tail) < 4:
            tail.insert(0, toks.pop())
        desc = " ".join(toks).strip()
        low = desc.lower()
        if len(tail) < 4:
            if len(tail) and not any(w in low for w in SKIP):
                notes.append(f"Skipped a line on {date_s} in {scheme}: could not find amount, units and price.")
            continue
        if any(w in low for w in SKIP):
            continue
        amount, units, nav, _bal = (_num(t) for t in tail)
        if units == 0 or nav <= 0:
            continue
        kind = desc
        if units < 0 and not REVERSAL.search(low) and not any(
                w in low for w in ("redemption", "switch out", "switch-out", "sell")):
            kind = (desc + " Redemption").strip()
        rows.append((date_s, scheme, kind, abs(units), nav))
    if not rows:
        raise CasError("No transactions found. This may be a summary statement. Download the detailed CAS "
                       "(with transactions) from CAMS or KFintech, or use the CSV route.")
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date", "scheme", "transaction", "units", "nav"])
    w.writerows(rows)
    return out.getvalue(), notes


def read_cas(data: bytes, password: str | None = None) -> tuple[str, list[str]]:
    """PDF bytes -> (csv text, notes). Convenience wrapper."""
    return cas_to_csv(pdf_to_text(data, password))
