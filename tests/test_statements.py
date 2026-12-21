from datetime import date

from itr_copilot.statements import (SAMPLE_STATEMENT, financial_year, parse_date, parse_number,
                                    parse_statement, summarise_result)

TODAY = date(2026, 12, 21)


def test_financial_year():
    assert financial_year(date(2026, 12, 21))[2] == "FY 2026-27"
    assert financial_year(date(2027, 3, 31))[2] == "FY 2026-27"
    assert financial_year(date(2026, 3, 31))[2] == "FY 2025-26"


def test_date_and_number_formats():
    for s in ("2024-05-06", "06-05-2024", "06/05/2024", "06-May-2024", "06 May 2024"):
        assert parse_date(s) == date(2024, 5, 6)
    assert parse_date("junk") is None
    assert parse_number("1,234.50") == 1234.5
    assert parse_number("Rs 1,000") == 1000
    assert parse_number("(250.00)") == -250
    assert parse_number("") is None


def test_sample_fifo_and_fy_split():
    r = parse_statement(SAMPLE_STATEMENT, TODAY)
    held = {}
    for l in r.lots:
        held[l.fund] = held.get(l.fund, 0) + l.units
    assert round(held["Flexi Cap Fund"], 3) == 1200 + 500 + 400 - 100
    assert round(held["Nifty 50 Index"], 3) == 800 - 150
    assert round(held["Small Cap Fund"], 3) == 500 and round(held["Midcap Fund"], 3) == 990
    # FIFO: the Flexi redemption of 100 comes from the 2017 lot
    leg = [x for x in r.realised if x.fund == "Flexi Cap Fund"][0]
    assert leg.buy_date == date(2017, 6, 1) and leg.long_term
    assert round(leg.cost, 2) == 3800.0   # grandfathered to the 31 Jan 2018 NAV (38), not 32
    # sales in FY 2026-27 only: Aug flexi, Oct small cap, Dec midcap; the Mar 2025 sale is excluded
    assert len(r.realised) == 4 and len(r.realised_this_fy) == 3
    small = [x for x in r.realised_this_fy if x.fund == "Small Cap Fund"][0]
    assert not small.long_term and round(small.gain) == 57000
    assert r.needs_2018_nav == []          # the 2017 lot carries its 31 Jan 2018 NAV
    assert r.last_nav["Small Cap Fund"] == 168.0


def test_grandfathering_applies_when_nav_given():
    text = ("date,scheme,transaction,units,nav,nav_31jan2018\n"
            "2017-06-01,A Fund,Purchase,100,30,40\n"
            "2026-06-01,A Fund,Redemption,100,90,\n")
    r = parse_statement(text, TODAY)
    leg = r.realised[0]
    assert leg.cost == 4000.0          # FMV 40 is higher than cost 30, lower than sale 90
    assert round(leg.gain) == 5000
    assert not r.needs_2018_nav or r.needs_2018_nav == []


def test_oversell_warns_and_caps():
    text = "date,fund,type,units,nav\n2024-01-01,X,Purchase,10,10\n2025-01-01,X,Redemption,25,12\n"
    r = parse_statement(text, TODAY)
    assert any("exceeds" in w for w in r.warnings)
    assert round(sum(x.units for x in r.realised), 3) == 10
    assert r.lots == []


def test_amount_instead_of_nav_and_other_delimiters():
    text = "Date;Scheme Name;Transaction Type;Units;Amount\n01/04/2024;Y Fund;SIP;50;5,000.00\n"
    r = parse_statement(text, TODAY)
    assert len(r.lots) == 1 and r.lots[0].buy_nav == 100.0
    tab = "date\tscheme\tunits\tnav\n2024-04-01\tZ Fund\t10\t20\n"
    assert len(parse_statement(tab, TODAY).lots) == 1   # no type column: treated as purchases


def test_bad_rows_are_reported_not_dropped_silently():
    text = ("date,scheme,transaction,units,nav\n"
            "not-a-date,A,Purchase,10,10\n"
            "2024-01-01,A,Dividend Payout,10,10\n"
            "2024-01-01,A,Purchase,10,10\n"
            "2099-01-01,A,Purchase,10,10\n")
    r = parse_statement(text, TODAY)
    assert r.rows_read == 4 and r.rows_used == 1
    assert len(r.warnings) >= 3


def test_missing_columns_and_empty():
    assert "Could not find" in parse_statement("foo,bar\n1,2\n", TODAY).warnings[0]
    assert parse_statement("", TODAY).warnings


def test_same_day_switch_not_flagged_as_oversell():
    text = ("date,scheme,transaction,units,nav\n2024-01-01,A,Purchase,10,10\n"
            "2025-06-01,A,Switch Out,10,12\n2025-06-01,B,Switch In,8,15\n")
    r = parse_statement(text, TODAY)
    assert not r.warnings and len(r.realised) == 1 and r.lots[0].fund == "B"


def test_summary():
    s = summarise_result(parse_statement(SAMPLE_STATEMENT, TODAY))
    assert s["fy"] == "FY 2026-27" and s["sales_this_fy"] == 3 and s["funds"] == 4


def test_sample_gives_a_real_harvest_saving():
    from itr_copilot.portfolio import harvest_plan
    r = parse_statement(SAMPLE_STATEMENT, TODAY)
    plan = harvest_plan(r.lots, r.last_nav, TODAY, r.realised_this_fy)
    assert plan.tax_before > plan.tax_after > 0
    assert plan.loss_harvest and plan.gain_harvest
