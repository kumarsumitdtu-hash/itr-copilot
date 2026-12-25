"""Deeper market taxation: traders, fund types, trading charges, corporate actions,
foreign shares and RSUs, dividends.

Rules are for resident individuals. Capital gains rates are those in force for
transfers after 23 July 2024 (unchanged for FY 2026-27 by Budget 2026). STT on
futures and options was raised from 1 April 2026. Sources are listed in the README.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .tax_engine import TaxProfile, compute_tax

# --------------------------------------------------------------------------- #
# 1. Capital gains by asset / fund type
# --------------------------------------------------------------------------- #
# Each rule depends on three things: what was sold, when it was bought and when it
# was sold. Key dates:
#   31 Jan 2018  grandfathering date for listed equity (Section 112A)
#   1 Apr 2018   112A starts (earlier long-term equity gains were exempt)
#   1 Apr 2023   debt funds bought from here are always slab-taxed (Section 50AA);
#                gold / international funds bought from here were "specified" funds
#                (slab) until the definition changed on 1 Apr 2025
#   23 Jul 2024  Finance (No. 2) Act 2024: 20% STCG and 12.5% LTCG on equity,
#                12/24-month holding periods, indexation removed
#   1 Apr 2026   Budget 2026: SGB exemption only for original subscribers who hold
#                to maturity

D_GF = date(2018, 1, 31)
D_112A = date(2018, 4, 1)
D_DEBT = date(2023, 4, 1)
D_JUL24 = date(2024, 7, 23)
D_FY25 = date(2024, 4, 1)
D_APR25 = date(2025, 4, 1)
D_APR26 = date(2026, 4, 1)

# Cost Inflation Index, keyed by the first year of the financial year (2001 = FY 2001-02).
CII = {2001: 100, 2002: 105, 2003: 109, 2004: 113, 2005: 117, 2006: 122, 2007: 129, 2008: 137, 2009: 148,
       2010: 167, 2011: 184, 2012: 200, 2013: 220, 2014: 240, 2015: 254, 2016: 264, 2017: 272, 2018: 280,
       2019: 289, 2020: 301, 2021: 317, 2022: 331, 2023: 348, 2024: 363, 2025: 376}

ASSETS: dict[str, str] = {
    "equity_share": "Listed Indian shares (STT paid)",
    "equity_fund": "Equity mutual fund: equity, ELSS, index, equity ETF, arbitrage, aggressive hybrid (65%+ Indian equity)",
    "equity_fof": "Fund of funds putting 90%+ in equity ETFs",
    "reit_invit": "Listed REIT or InvIT units",
    "debt_fund": "Debt mutual fund (65%+ in debt or money market): liquid, gilt, corporate bond, debt FoF",
    "gold_intl_fund": "Gold, silver or international fund / fund of funds (not listed)",
    "hybrid_fund": "Hybrid fund with 35-65% Indian equity, balanced advantage, multi-asset",
    "listed_etf_other": "Gold, silver or international ETF (listed)",
    "sgb": "Sovereign Gold Bond",
    "listed_bond": "Listed bond or debenture",
    "unlisted_bond": "Unlisted bond or debenture",
    "foreign_share": "Foreign shares (US stocks, RSUs, ESPP)",
    "unlisted_share": "Unlisted Indian shares (startup ESOPs, pre-IPO)",
}
ALIASES = {"debt_fund_new": "debt_fund", "debt_fund_old": "debt_fund", "other_fund": "gold_intl_fund"}
EQUITY_112A = {"equity_share", "equity_fund", "equity_fof", "reit_invit"}
GRANDFATHERED = {"equity_share", "equity_fund", "reit_invit"}
SGB_MODES = {
    "exchange": "Sold on the stock exchange",
    "rbi_maturity_original": "Redeemed with RBI at maturity, bought at issue (original subscriber)",
    "rbi_maturity_secondary": "Redeemed with RBI at maturity, bought on the exchange",
    "rbi_early": "Early redemption with RBI (after 5 years)",
}

# Kept for older callers.
ASSET_RULES = ASSETS


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    raise ValueError(d)


def months_held(buy: date, sell: date) -> int:
    m = (sell.year - buy.year) * 12 + sell.month - buy.month
    return m if sell.day >= buy.day else m - 1


def fy_start(d: date) -> int:
    return d.year if d.month >= 4 else d.year - 1


def classify(asset: str, buy: date, sell: date, sgb_mode: str = "exchange") -> dict:
    """The rule that applies: holding period, rates and what reduces the gain.

    st / lt are "slab", a rate, or "exempt". lt_index: rate applies to the indexed gain.
    lt_choice: the lower of 10% without and 20% with indexation (listed securities
    before 23 July 2024). lt_months None means slab-rate whatever the holding period.
    """
    asset = ALIASES.get(asset, asset)
    if asset not in ASSETS:
        raise ValueError(f"unknown asset {asset}")
    new = sell >= D_JUL24
    r = {"asset": asset, "lt_months": None, "st": "slab", "lt": "slab", "lt_index": False, "lt_choice": False,
         "exemption": 0, "grandfather": False, "notes": []}
    n = r["notes"]

    if asset == "equity_fof" and not new:
        asset = "gold_intl_fund"
        n.append("Before 23 July 2024 a fund of equity ETFs was not equity-oriented, so the non-equity fund rules apply.")

    if asset in EQUITY_112A:
        r.update(lt_months=12, st=0.20 if new else 0.15, lt=0.125 if new else 0.10,
                 exemption=125_000 if sell >= D_FY25 else 100_000)
        if asset == "reit_invit" and not new:
            r["lt_months"] = 36
            n.append("Before 23 July 2024, REIT and InvIT units became long-term after 36 months.")
        if asset in GRANDFATHERED and buy <= D_GF:
            r["grandfather"] = True
        n.append({"equity_share": "Listed shares sold on the exchange with STT paid. Off-market sales don't get these rates.",
                  "equity_fund": "Equity-oriented fund. ELSS units can only be sold after their 3-year lock-in.",
                  "equity_fof": "Counts as equity-oriented because 90%+ sits in equity ETFs.",
                  "reit_invit": "Listed units. Distributions (interest, dividend, debt repayment) are taxed separately."}[asset])
        sec = "Short-term: Section 111A. Long-term: Section 112A"
        n.append(f"{sec}, {'12.5%' if new else '10%'} above Rs {'1.25' if r['exemption'] == 125_000 else '1'} lakh "
                 f"of long-term equity gains a year, no indexation. "
                 + ("Rates for sales on or after 23 July 2024." if new else "Rates for sales before 23 July 2024."))
        return r

    if asset == "debt_fund":
        if buy >= D_DEBT:
            n.append("Debt fund units bought on or after 1 April 2023 are taxed at your slab rate however long you "
                     "hold them (Section 50AA). No indexation.")
            return r
        if new:
            r.update(lt_months=24, lt=0.125)
            n.append("Bought before 1 April 2023 and sold on or after 23 July 2024: long-term after 24 months, "
                     "12.5% without indexation.")
        else:
            r.update(lt_months=36, lt=0.20, lt_index=True)
            n.append("Bought before 1 April 2023 and sold before 23 July 2024: long-term after 36 months, 20% "
                     "with indexation.")
        return r

    if asset in ("gold_intl_fund", "listed_etf_other"):
        listed = asset == "listed_etf_other"
        if buy >= D_DEBT and sell < D_APR25:
            n.append("Bought on or after 1 April 2023 and sold before 1 April 2025: this was a 'specified mutual "
                     "fund' (35% or less in Indian equity), so slab rate whatever the holding period.")
            return r
        if new:
            r.update(lt_months=12 if listed else 24, lt=0.125)
            n.append(("Listed units" if listed else "Unlisted fund units")
                     + f": long-term after {12 if listed else 24} months, 12.5% without indexation; short-term "
                     "at slab rate.")
        else:
            r.update(lt_months=36, lt=0.20, lt_index=True)
            n.append("Sold before 23 July 2024: long-term after 36 months, 20% with indexation; short-term at slab.")
        if buy >= D_DEBT and sell >= D_APR25:
            n.append("From 1 April 2025 these funds are no longer 'specified' funds, so normal capital gains "
                     "rules apply even though you bought after 1 April 2023.")
        return r

    if asset == "hybrid_fund":
        if new:
            r.update(lt_months=24, lt=0.125)
            n.append("More than 35% but less than 65% in Indian equity: never a 'specified' fund. Long-term after "
                     "24 months, 12.5% without indexation; short-term at slab rate.")
        else:
            r.update(lt_months=36, lt=0.20, lt_index=True)
            n.append("Sold before 23 July 2024: long-term after 36 months, 20% with indexation; short-term at slab.")
        return r

    if asset == "sgb":
        if sgb_mode not in SGB_MODES:
            raise ValueError(f"unknown SGB mode {sgb_mode}")
        if sgb_mode != "exchange":
            if sgb_mode == "rbi_maturity_original":
                r.update(st="exempt", lt="exempt")
                n.append("Redeemed with RBI at maturity by the original subscriber: the gain is exempt.")
                return r
            if sell < D_APR26:
                r.update(st="exempt", lt="exempt")
                n.append("Any redemption with RBI before 1 April 2026 was exempt, whoever held the bond.")
                return r
            n.append("From 1 April 2026 (Budget 2026) only original subscribers who hold to maturity are exempt. "
                     + ("Redeeming a bond you bought on the exchange" if sgb_mode == "rbi_maturity_secondary"
                        else "Early redemption") + " is taxed like any listed security.")
        r["lt_months"] = 12
        if new:
            r["lt"] = 0.125
            n.append("Listed: long-term after 12 months, 12.5% without indexation; short-term at slab rate.")
        else:
            r.update(lt=0.10, lt_choice=True)
            n.append("Sold before 23 July 2024: long-term after 12 months, the lower of 10% without indexation and "
                     "20% with indexation; short-term at slab rate.")
        n.append("The 2.5% yearly interest is taxed at your slab rate every year, whatever happens on redemption.")
        return r

    if asset == "listed_bond":
        r.update(lt_months=12, lt=0.125 if new else 0.10)
        n.append(f"Listed: long-term after 12 months, {'12.5%' if new else '10%'} without indexation "
                 "(bonds never get indexation); short-term at slab rate. Market-linked debentures are always slab.")
        return r

    if asset == "unlisted_bond":
        if new:
            n.append("Unlisted bonds and debentures sold on or after 23 July 2024 are taxed at slab rate however "
                     "long you hold them (Section 50AA).")
        else:
            r.update(lt_months=36, lt=0.20)
            n.append("Sold before 23 July 2024: long-term after 36 months, 20% without indexation (not allowed on "
                     "debentures); short-term at slab rate.")
        return r

    # foreign_share, unlisted_share
    if new:
        r.update(lt_months=24, lt=0.125)
        n.append("Not listed in India: long-term after 24 months, 12.5% without indexation; short-term at slab rate.")
    else:
        r.update(lt_months=36, lt=0.20, lt_index=True)
        n.append("Sold before 23 July 2024: long-term after 36 months, 20% with indexation; short-term at slab.")
    if asset == "foreign_share":
        n.append("Report the shares in Schedule FA and file ITR-2 or ITR-3. Convert at the SBI TT buying rate.")
    return r


def _inr(x: float) -> str:
    """Indian digit grouping, matching the web page: Rs 2,41,196."""
    x = round(x)
    s = str(abs(x))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return ("-" if x < 0 else "") + "Rs " + s


def _fmt_rate(x) -> str:
    return "exempt" if x == "exempt" else f"{x * 100:g}%"


def asset_gain_tax(asset: str, buy: date, sell: date, gain: float | None = None, slab_rate_pct: float = 30,
                   ltcg_exemption_left: float | None = None, original_sgb_redemption: bool = False, *,
                   cost: float | None = None, sale_value: float | None = None, fmv_31jan2018: float | None = None,
                   sgb_mode: str | None = None) -> dict:
    """Tax on one sale. Give cost and sale_value (needed for indexation and grandfathering),
    or just gain for the newer rules."""
    if sell < buy:
        raise ValueError("sale date is before the purchase date")
    if sell < D_112A:
        raise ValueError("sales before 1 April 2018 are not covered")
    if cost is None or sale_value is None:
        if gain is None:
            raise ValueError("give gain, or cost and sale_value")
        cost, sale_value = (0.0, gain) if gain >= 0 else (-gain, 0.0)
    mode = sgb_mode or ("rbi_maturity_original" if original_sgb_redemption else "exchange")
    r = classify(asset, buy, sell, mode)
    notes = list(r["notes"])
    held = months_held(buy, sell)
    lt_m = r["lt_months"]
    long_term = lt_m is not None and sell > add_months(buy, lt_m)
    out = {"asset": ASSETS[r["asset"]], "months_held": held, "cost": round(cost), "sale_value": round(sale_value),
           "gain": round(sale_value - cost), "cost_used": round(cost), "exempt": 0, "taxable_gain": 0, "tax": 0,
           "tax_with_cess": 0, "long_term": long_term, "lt_months": lt_m, "notes": notes,
           "long_term_from": add_months(buy, lt_m) + timedelta(days=1) if lt_m else None}
    rate = r["lt"] if long_term else r["st"]
    if rate == "exempt":
        out.update(type="Exempt", rate="exempt", note=" ".join(notes))
        return out

    cost_used = cost
    if long_term and r["grandfather"]:
        if fmv_31jan2018 is None:
            notes.append("Bought on or before 31 January 2018: enter the value on 31 January 2018 to apply "
                         "grandfathering; without it the actual cost is used.")
        else:
            cost_used = max(cost, min(fmv_31jan2018, sale_value))
            notes.append(f"Grandfathering: cost taken as {_inr(cost_used)}, the higher of your actual cost and the "
                         "lower of the 31 January 2018 value and the sale value.")
    rate_label = "slab" if rate == "slab" else _fmt_rate(rate)
    tax_gain = sale_value - cost_used
    if long_term and (r["lt_index"] or r["lt_choice"]):
        if buy < date(2001, 4, 1):
            raise ValueError("indexation needs a purchase date on or after 1 April 2001")
        idx_cost = cost * CII[fy_start(sell)] / CII[fy_start(buy)]
        idx_gain = sale_value - idx_cost
        if r["lt_index"]:
            cost_used, tax_gain, rate = idx_cost, idx_gain, 0.20
            rate_label = "20% with indexation"
            notes.append(f"Indexed cost: {_inr(idx_cost)} (CII {CII[fy_start(buy)]} to {CII[fy_start(sell)]}).")
        elif max(idx_gain, 0) * 0.20 < max(tax_gain, 0) * 0.10:
            cost_used, tax_gain, rate = idx_cost, idx_gain, 0.20
            rate_label = "20% with indexation (lower)"
        else:
            rate_label = "10% without indexation (lower)"
    out["cost_used"] = round(cost_used)
    out["gain_after_adjustments"] = round(tax_gain)
    if lt_m is None:
        out["type"] = "Slab rate, any holding period"
    else:
        out["type"] = "Long-term (LTCG)" if long_term else "Short-term (STCG)"
    if rate == "slab":
        rate_label = f"slab ({slab_rate_pct:g}%)"
    out["rate"] = rate_label
    if tax_gain <= 0:
        out["type"] = ("Long-term" if long_term else "Short-term") + " loss" if lt_m is not None else "Loss"
        notes.append("A long-term loss can be set off only against long-term gains; a short-term loss against any "
                     "capital gain. Carry forward 8 years if you file on time.")
        out["note"] = " ".join(notes)
        return out
    taxable = tax_gain
    if long_term and r["exemption"]:
        left = r["exemption"] if ltcg_exemption_left is None else min(max(ltcg_exemption_left, 0), r["exemption"])
        out["exempt"] = round(min(taxable, left))
        taxable -= out["exempt"]
    rate_num = slab_rate_pct / 100 if rate == "slab" else rate
    tax = taxable * rate_num
    out.update(taxable_gain=round(taxable), tax=round(tax), tax_with_cess=round(tax * 1.04))
    if not long_term and lt_m and sell >= D_JUL24:
        ltf = out["long_term_from"]
        notes.append(f"It becomes long-term if you sell on or after {ltf.day} {ltf:%b %Y}.")
        out["long_term_after_months"] = lt_m
    out["note"] = " ".join(notes)
    return out


# --------------------------------------------------------------------------- #
# 2. Trader tax: intraday, F&O, delivery
# --------------------------------------------------------------------------- #

BASIC_EXEMPTION = {"new": 400_000, "old": 250_000}


def fo_turnover(trade_pnls: list[float]) -> float:
    """ICAI Guidance Note (Aug 2022): F&O turnover = sum of absolute profit and loss
    of each trade. Option premium is no longer added."""
    return sum(abs(x) for x in trade_pnls)


def trader_tax(*, salary: float = 0, other_income: float = 0, intraday_pnl: float = 0, intraday_turnover: float = 0,
               fo_pnl: float = 0, fo_turnover_amt: float = 0, fo_expenses: float = 0, stcg: float = 0,
               ltcg: float = 0, used_44ad_in_last_5_years: bool = False, age: int = 30,
               regime: str = "new") -> dict:
    """Heads, set-off, audit and tax for a salaried person who also trades.

    - Intraday equity = speculative business income. A speculative loss is set off
      only against speculative income; carry forward 4 years.
    - F&O = non-speculative business income. Expenses (brokerage, internet, advisory,
      STT) are deductible. A loss can be set off against any income except salary in
      the same year; the rest carries forward 8 years (return filed on time).
    - Delivery trades = capital gains.
    """
    spec = intraday_pnl
    nonspec = fo_pnl - fo_expenses
    notes = []
    stcg_left, ltcg_left, other_left, spec_left = stcg, ltcg, other_income, max(spec, 0)
    spec_loss_cf = -spec if spec < 0 else 0
    nonspec_income = max(nonspec, 0)
    biz_loss = -nonspec if nonspec < 0 else 0
    # Set off non-speculative business loss: speculative profit, other income, STCG, LTCG (never salary).
    for name in ("spec", "other", "stcg", "ltcg"):
        if biz_loss <= 0:
            break
        pool = {"spec": spec_left, "other": other_left, "stcg": stcg_left, "ltcg": ltcg_left}[name]
        used = min(pool, biz_loss)
        biz_loss -= used
        if name == "spec":
            spec_left -= used
        elif name == "other":
            other_left -= used
        elif name == "stcg":
            stcg_left -= used
        else:
            ltcg_left -= used
    if fo_pnl - fo_expenses < 0:
        notes.append("F&O loss set off against other income and capital gains, never against salary.")
    if spec_loss_cf:
        notes.append("Intraday (speculative) loss can only be set off against speculative income; it carries "
                     "forward 4 years.")
    if biz_loss:
        notes.append("Unabsorbed F&O loss carries forward 8 years, but only if the return is filed by the due date.")

    slab_income = other_left + spec_left + nonspec_income
    p = TaxProfile(age=age, salary=salary, other_income=slab_income, stcg_111a=stcg_left, ltcg_112a=ltcg_left)
    tax = compute_tax(p, regime)
    turnover = intraday_turnover + fo_turnover_amt
    total_income = tax.taxable_income
    exemption = BASIC_EXEMPTION[regime] if age < 60 else (300_000 if age < 80 else 500_000)
    if turnover > 100_000_000:
        audit, why = True, "Turnover is above Rs 10 crore (Section 44AB)."
    elif used_44ad_in_last_5_years and (nonspec + spec) < 0.06 * turnover and total_income > exemption:
        audit, why = True, ("You used presumptive taxation in the last 5 years and now show profit below 6% of "
                            "turnover with income above the basic exemption (Sections 44AD(4) and 44AB(e)).")
    else:
        audit, why = False, "Turnover is under Rs 10 crore and the 44AD lock-in doesn't apply."
    return {
        "speculative_income": round(max(spec, 0)), "non_speculative_income": round(nonspec),
        "turnover": round(turnover), "tax_audit": audit, "audit_reason": why,
        "itr_form": "ITR-3", "due_date": "31 October 2026" if audit else "31 August 2026",
        "carry_forward_business_loss": round(biz_loss), "carry_forward_speculative_loss": round(spec_loss_cf),
        "taxable_income": tax.taxable_income, "total_tax": tax.total_tax, "regime": regime,
        "notes": notes + ["Pay advance tax on trading profits: 15%, 45%, 75%, 100% by 15 Jun, Sep, Dec, Mar."],
    }


# --------------------------------------------------------------------------- #
# 3. Trading charges (contract-note style)
# --------------------------------------------------------------------------- #

# Approximate statutory rates as fractions. STT for F&O from 1 Apr 2026.
CHARGE_RATES = {
    #            STT buy, STT sell, stamp (buy), exchange txn, applies to
    "delivery": {"stt_buy": 0.001, "stt_sell": 0.001, "stamp": 0.00015, "exch": 0.0000297},
    "intraday": {"stt_buy": 0.0, "stt_sell": 0.00025, "stamp": 0.00003, "exch": 0.0000297},
    "futures": {"stt_buy": 0.0, "stt_sell": 0.0005, "stamp": 0.00002, "exch": 0.0000173},
    "options": {"stt_buy": 0.0, "stt_sell": 0.0015, "stamp": 0.00003, "exch": 0.0003503},  # on premium
}
SEBI_FEE = 0.000001
GST = 0.18


def trade_charges(segment: str, buy_value: float, sell_value: float, brokerage_per_order: float = 20,
                  orders: int = 2, dp_charge: float = 0) -> dict:
    """Charges for one round trip. For options, values are premium turnover."""
    r = CHARGE_RATES[segment]
    turnover = buy_value + sell_value
    brokerage = brokerage_per_order * orders
    stt = buy_value * r["stt_buy"] + sell_value * r["stt_sell"]
    stamp = buy_value * r["stamp"]
    exch = turnover * r["exch"]
    sebi = turnover * SEBI_FEE
    gst = (brokerage + exch + sebi + dp_charge) * GST
    total = brokerage + stt + stamp + exch + sebi + gst + dp_charge
    gross = sell_value - buy_value
    return {"segment": segment, "turnover": round(turnover), "brokerage": round(brokerage, 2), "stt": round(stt, 2),
            "stamp_duty": round(stamp, 2), "exchange": round(exch, 2), "sebi": round(sebi, 2), "gst": round(gst, 2),
            "dp_charge": round(dp_charge, 2), "total_charges": round(total, 2), "gross_pnl": round(gross, 2),
            "net_pnl": round(gross - total, 2),
            "breakeven_move_pct": round(total / buy_value * 100, 3) if buy_value else None}


# --------------------------------------------------------------------------- #
# 4. Corporate actions and buybacks
# --------------------------------------------------------------------------- #

@dataclass
class ShareLot:
    symbol: str
    qty: float
    buy_date: date
    cost: float  # total cost of the lot


def apply_split(lot: ShareLot, factor: float) -> ShareLot:
    """Split (e.g. 1 share of Rs 10 into 5 of Rs 2: factor 5). Same total cost, same date."""
    return ShareLot(lot.symbol, lot.qty * factor, lot.buy_date, lot.cost)


def apply_bonus(lot: ShareLot, new_per: float, held_per: float, allotment: date) -> list[ShareLot]:
    """Bonus (e.g. 1:1). Original lot unchanged; bonus shares are a new lot with zero cost
    acquired on the allotment date, so they have their own holding period."""
    bonus = lot.qty * new_per / held_per
    return [lot, ShareLot(lot.symbol, bonus, allotment, 0.0)]


def buyback_tax(sell_date: date, qty: float, price: float, cost: float, slab_rate_pct: float = 30,
                buy_date: date | None = None) -> dict:
    """Buyback by a listed company, for a non-promoter shareholder.

    From 1 Apr 2026 (Budget 2026) the proceeds are capital gains. From 1 Oct 2024 to
    31 Mar 2026 the full proceeds were a deemed dividend at slab rate, and the cost
    became a capital loss you could use elsewhere.
    """
    proceeds = qty * price
    if sell_date >= date(2026, 4, 1):
        res = asset_gain_tax("equity_share", buy_date or date(2000, 1, 1), sell_date, slab_rate_pct=slab_rate_pct,
                             cost=cost, sale_value=proceeds)
        return {"treatment": "capital gains (from 1 Apr 2026)", "gain": round(proceeds - cost), **res}
    if sell_date >= date(2024, 10, 1):
        tax = proceeds * slab_rate_pct / 100
        return {"treatment": "deemed dividend (1 Oct 2024 to 31 Mar 2026)", "dividend": round(proceeds),
                "tax": round(tax), "tax_with_cess": round(tax * 1.04), "capital_loss_created": round(cost)}
    return {"treatment": "exempt for the shareholder (company paid buyback tax)", "tax": 0}


# --------------------------------------------------------------------------- #
# 5. Foreign shares, RSUs and ESPP
# --------------------------------------------------------------------------- #

def rsu_sale(vest_date: date, sell_date: date, shares: float, fmv_at_vest_usd: float, sale_price_usd: float,
             usd_inr_vest: float, usd_inr_sale: float, slab_rate_pct: float = 30) -> dict:
    """RSUs: taxed twice. At vesting, FMV is a salary perquisite (employer deducts TDS).
    At sale, the gain over that FMV is a capital gain on a foreign share.
    Convert at the SBI telegraphic-transfer buying rate (Rule 115)."""
    perq = shares * fmv_at_vest_usd * usd_inr_vest
    sale = shares * sale_price_usd * usd_inr_sale
    cg = asset_gain_tax("foreign_share", vest_date, sell_date, slab_rate_pct=slab_rate_pct, cost=perq, sale_value=sale)
    return {
        "perquisite_at_vest": round(perq), "cost_for_capital_gains": round(perq), "sale_value": round(sale),
        "capital_gain": round(sale - perq), **{k: v for k, v in cg.items() if k not in ("asset", "cost", "sale_value", "gain")},
        "checklist": [
            "Report the shares in Schedule FA (calendar-year basis) even if you sold them; skipping it can bring "
            "a Rs 10 lakh penalty under the Black Money Act.",
            "Claim credit for US tax withheld on dividends by filing Form 67 before the ITR.",
            "File ITR-2 (or ITR-3): ITR-1 is not allowed with foreign assets.",
            "Exchange rates: SBI TT buying rate on the last day of the month before the vest or sale.",
        ],
    }


# --------------------------------------------------------------------------- #
# 6. Dividends
# --------------------------------------------------------------------------- #

def dividend_tax(dividends_by_payer: dict[str, float], slab_rate_pct: float = 30) -> dict:
    """Dividends and MF IDCW are taxed at slab rate. A company or fund deducts 10% TDS when it
    pays you more than Rs 10,000 in a year. From FY 2026-27 no deduction is allowed for
    interest paid to earn dividend or MF income."""
    total = sum(dividends_by_payer.values())
    tds = sum(v * 0.10 for v in dividends_by_payer.values() if v > 10_000)
    tax = total * slab_rate_pct / 100 * 1.04
    return {"total": round(total), "tds_deducted": round(tds), "tax_due": round(tax),
            "balance_payable": round(tax - tds),
            "payers_with_tds": [k for k, v in dividends_by_payer.items() if v > 10_000],
            "note": "Report the gross dividend in Schedule OS and claim the TDS; the 15G/15H route avoids TDS "
                    "if your total income is below the taxable limit."}
