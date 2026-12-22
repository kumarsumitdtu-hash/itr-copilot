import io
from datetime import date

import pytest
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from itr_copilot.cas import CasError, cas_to_csv, pdf_to_text, read_cas
from itr_copilot.statements import parse_statement

LINES = [
    "Consolidated Account Statement",
    "Folio No: 10234567 / 12  PAN: ABCDE1234F",
    "128TSGPG-Example Flexi Cap Fund - Direct Plan - Growth ISIN: INF000A01AB1 (Advisor: DIRECT) Registrar : CAMS",
    "Opening Unit Balance: 0.000",
    "01-Jun-2017 Purchase 38,400.00 1,200.000 32.0000 1,200.000",
    "01-Apr-2022 Systematic Investment Purchase - Instalment No. 1 27,500.00 500.000 55.0000 1,700.000",
    "01-Apr-2022 *** Stamp Duty *** 1.38",
    "14-Aug-2026 Redemption (8,850.00) (100.000) 88.5000 1,600.000",
    "Closing Unit Balance: 1,600.000",
    "Folio No: 55501234",
    "ABC12-Sample Small Cap Fund - Regular Plan - Growth ISIN: INF000B02CD2 (Advisor: ARN-1234) Registrar : KFINTECH",
    "05-Mar-2026 Purchase 260,000.00 2,000.000 130.0000 2,000.000",
    "05-Oct-2026 Switch Out - To Other Fund (252,000.00) (1,500.000) 168.0000 500.000",
]


def make_pdf(password=None) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for ln in LINES:
        c.setFont("Helvetica", 7)
        c.drawString(20, y, ln)
        y -= 14
    c.save()
    data = buf.getvalue()
    if not password:
        return data
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    w.encrypt(password, algorithm="AES-256")
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def test_text_to_csv_and_into_lots():
    csv_text, notes = cas_to_csv("\n".join(LINES))
    r = parse_statement(csv_text, date(2026, 12, 22))
    held = {}
    for lot in r.lots:
        held[lot.fund] = held.get(lot.fund, 0) + lot.units
    assert held == {"Example Flexi Cap Fund - Direct Plan - Growth": 1600.0,
                    "Sample Small Cap Fund - Regular Plan - Growth": 500.0}
    assert len(r.realised_this_fy) == 2
    small = [x for x in r.realised if "Small" in x.fund][0]
    assert round(small.gain) == 57_000 and not small.long_term
    assert not any("exceeds" in w for w in r.warnings)


def test_pdf_round_trip_plain_and_encrypted():
    plain, _ = read_cas(make_pdf())
    assert "Example Flexi Cap Fund" in plain and plain.count("\n") >= 5
    enc = make_pdf("ABCDE1234F01011990")
    csv_text, _ = read_cas(enc, "ABCDE1234F01011990")
    assert csv_text == plain
    with pytest.raises(CasError, match="password protected"):
        pdf_to_text(enc)
    with pytest.raises(CasError, match="did not open"):
        pdf_to_text(enc, "wrong")


def test_helpful_errors():
    with pytest.raises(CasError, match="No transactions"):
        cas_to_csv("Summary statement\nFolio 1\nTotal value 1,000.00")
    with pytest.raises(CasError, match="Could not read"):
        pdf_to_text(b"not a pdf at all")
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.showPage(); c.save()
    with pytest.raises(CasError, match="no readable text"):
        pdf_to_text(buf.getvalue())


def test_scheme_code_prefix_is_stripped_but_real_names_are_kept():
    csv_text, _ = cas_to_csv("HDFC Top 100 Fund ISIN: X\n01-Jan-2024 Purchase 1,000.00 10.000 100.0000 10.000")
    assert "HDFC Top 100 Fund" in csv_text
