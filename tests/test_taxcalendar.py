from datetime import date

from itr_copilot.taxcalendar import build_calendar, next_up, to_ics

TODAY = date(2026, 12, 22)


def titles(evs):
    return [e.title for e in evs]


def test_dates_statuses_and_order():
    evs = build_calendar(TODAY, tax_after_tds=100_000)
    assert [e.when for e in evs] == sorted(e.when for e in evs)
    by = {e.title: e for e in evs}
    assert by["ITR due date, AY 2026-27"].status == "past"
    assert by["Last day for a belated return, AY 2026-27"].days == 9
    assert by["Last day for a belated return, AY 2026-27"].status == "soon"
    assert by["Last day to revise your AY 2026-27 return"].when == date(2027, 3, 31)
    assert by["Financial year ends: last day to act for FY 2026-27"].status == "later"


def test_advance_tax_instalments_add_up_and_follow_dates():
    evs = [e for e in build_calendar(TODAY, tax_after_tds=100_000) if e.kind == "tax"]
    assert [e.when for e in evs] == [date(2026, 6, 15), date(2026, 9, 15), date(2026, 12, 15), date(2027, 3, 15)]
    assert [e.amount for e in evs] == [15_000, 30_000, 30_000, 25_000] and sum(e.amount for e in evs) == 100_000


def test_no_advance_tax_below_10000_or_for_seniors():
    assert not [e for e in build_calendar(TODAY, tax_after_tds=9_999) if e.kind == "tax"]
    assert not [e for e in build_calendar(TODAY, tax_after_tds=500_000, age=61) if e.kind == "tax"]


def test_business_income_and_filed_flag():
    evs = build_calendar(TODAY, has_business_income=True, filed_ay_2026_27=True)
    assert any(e.when == date(2026, 8, 31) for e in evs)
    assert "Last day for a belated return, AY 2026-27" not in titles(evs)


def test_next_up_skips_past_and_assumed_dates_are_flagged():
    evs = build_calendar(TODAY, tax_after_tds=100_000)
    up = next_up(evs, 2)
    assert [e.when for e in up] == [date(2026, 12, 31), date(2027, 3, 15)]
    assert all(e.assumed for e in evs if e.title.startswith("ITR due date, AY 2027-28"))


def test_ics_is_valid_enough_and_skips_past():
    evs = build_calendar(TODAY, tax_after_tds=100_000)
    ics = to_ics(evs)
    assert ics.startswith("BEGIN:VCALENDAR") and ics.rstrip().endswith("END:VCALENDAR")
    assert ics.count("BEGIN:VEVENT") == ics.count("END:VEVENT") == len([e for e in evs if e.status != "past"])
    assert "DTSTART;VALUE=DATE:20261231" in ics and "TRIGGER:-P7D" in ics
    assert "DTSTART;VALUE=DATE:20260731" not in ics
    assert "DTSTART;VALUE=DATE:20260731" in to_ics(evs, include_past=True)
    assert "\r\n" in ics and "," not in ics.split("SUMMARY:")[1].split("\r\n")[0].replace("\\,", "")
