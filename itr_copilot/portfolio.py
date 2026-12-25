"""Mutual-fund / share portfolio tax engine: the hard part of an investor's ITR.

What it handles (listed equity shares and equity-oriented mutual funds):
- Lot-level holdings, the way a CAS (CAMS / KFintech) statement lists them.
- FIFO redemption: when you sell units of a fund, the oldest units go first.
  You can't pick lots, which changes which gains you realise.
- Grandfathering for units bought before 1 Feb 2018: cost is the higher of the
  actual cost and the lower of (31 Jan 2018 NAV, sale price) (Sec 112A).
- Set-off: short-term losses can be set off against short- or long-term gains;
  long-term losses only against long-term gains. Set-off happens BEFORE the
  Rs 1.25 lakh LTCG exemption, so losses booked against small LTCG are wasted.
- Harvesting plan for the current year:
    * gain harvesting: sell and rebuy long-term units to use the Rs 1.25 lakh
      exemption, raising your cost base for free;
    * loss harvesting: book unrealised losses to cut tax on gains already made.

Debt, gold, international and hybrid funds follow other rules and are left out of
the plan, with a note naming them. Rates as in FY 2025-26, unchanged for FY 2026-27 by Budget 2026.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .fundtype import is_equity

LTCG_EXEMPTION = 125_000
LTCG_RATE = 0.125
STCG_RATE = 0.20
GRANDFATHER_DATE = date(2018, 2, 1)


@dataclass
class Lot:
    fund: str
    units: float
    buy_date: date
    buy_nav: float
    nav_31jan2018: float | None = None   # only needed for units bought before 1 Feb 2018
    asset: str = "equity_fund"           # a key of markets.ASSETS; only equity types are harvested


@dataclass
class Realised:
    fund: str
    units: float
    buy_date: date
    sell_date: date
    cost: float
    sale_value: float
    long_term: bool
    asset: str = "equity_fund"

    @property
    def gain(self) -> float:
        return self.sale_value - self.cost


def is_long_term(buy: date, sell: date) -> bool:
    """Listed equity / equity MF: long-term if held for more than 12 months."""
    try:
        anniversary = buy.replace(year=buy.year + 1)
    except ValueError:  # 29 Feb
        anniversary = date(buy.year + 1, 3, 1)
    return sell > anniversary


def cost_basis(lot: Lot, units: float, sale_nav: float) -> float:
    actual = lot.buy_nav * units
    if lot.buy_date < GRANDFATHER_DATE and lot.nav_31jan2018:
        fmv = lot.nav_31jan2018 * units
        return max(actual, min(fmv, sale_nav * units))
    return actual


def redeem_fifo(lots: list[Lot], fund: str, units: float, sell_date: date, sell_nav: float) -> list[Realised]:
    """Split a redemption across lots oldest-first. Does not mutate `lots`."""
    fund_lots = sorted((l for l in lots if l.fund == fund), key=lambda l: l.buy_date)
    available = sum(l.units for l in fund_lots)
    if units > available + 1e-9:
        raise ValueError(f"only {available:.3f} units of {fund} held")
    out, left = [], units
    for lot in fund_lots:
        if left <= 1e-9:
            break
        take = min(lot.units, left)
        out.append(Realised(fund, take, lot.buy_date, sell_date, cost_basis(lot, take, sell_nav),
                            take * sell_nav, is_long_term(lot.buy_date, sell_date), lot.asset))
        left -= take
    return out


def tax_on_gains(stcg: float, ltcg: float, stcl: float = 0, ltcl: float = 0, exemption_used: float = 0) -> dict:
    """Apply set-off rules and the LTCG exemption. All inputs are positive amounts.

    Short-term loss is applied to STCG first (taxed at the higher 20%), then LTCG.
    Long-term loss is applied to LTCG only. Unused losses carry forward 8 years
    if the return is filed on time.
    """
    st_l, lt_l = stcl, ltcl
    lt_off = min(lt_l, ltcg)
    ltcg_net, lt_l = ltcg - lt_off, lt_l - lt_off
    st_off = min(st_l, stcg)
    stcg_net, st_l = stcg - st_off, st_l - st_off
    st_off2 = min(st_l, ltcg_net)
    ltcg_net, st_l = ltcg_net - st_off2, st_l - st_off2
    exemption = max(min(LTCG_EXEMPTION - exemption_used, ltcg_net), 0)
    tax = stcg_net * STCG_RATE + (ltcg_net - exemption) * LTCG_RATE
    return {
        "stcg_after_setoff": round(stcg_net), "ltcg_after_setoff": round(ltcg_net),
        "ltcg_exemption_used": round(exemption), "taxable_ltcg": round(ltcg_net - exemption),
        "tax": round(tax), "tax_with_cess": round(tax * 1.04),
        "carry_forward_stcl": round(st_l), "carry_forward_ltcl": round(lt_l),
    }


def summarise(realised: list[Realised]) -> dict:
    stcg = sum(r.gain for r in realised if not r.long_term and r.gain > 0)
    stcl = -sum(r.gain for r in realised if not r.long_term and r.gain < 0)
    ltcg = sum(r.gain for r in realised if r.long_term and r.gain > 0)
    ltcl = -sum(r.gain for r in realised if r.long_term and r.gain < 0)
    return {"stcg": round(stcg), "stcl": round(stcl), "ltcg": round(ltcg), "ltcl": round(ltcl),
            **tax_on_gains(stcg, ltcg, stcl, ltcl)}


@dataclass
class HarvestPlan:
    gain_harvest: list[dict] = field(default_factory=list)
    loss_harvest: list[dict] = field(default_factory=list)
    tax_before: float = 0
    tax_after: float = 0
    exemption_headroom: float = 0
    notes: list[str] = field(default_factory=list)


def harvest_plan(lots: list[Lot], navs: dict[str, float], today: date,
                 realised_this_year: list[Realised] | None = None) -> HarvestPlan:
    left_out = sorted({x.fund for x in [*lots, *(realised_this_year or [])] if not is_equity(x.asset)})
    lots = [l for l in lots if is_equity(l.asset)]
    realised_this_year = [r for r in realised_this_year or [] if is_equity(r.asset)]
    base = summarise(realised_this_year)
    plan = HarvestPlan(tax_before=base["tax"])
    trades: list[Realised] = []

    # 1) Loss harvesting: sell only units whose loss cuts tax on gains already booked. Short-term
    # losses work against any gain, long-term losses only against taxable long-term gains.
    for fund in sorted({l.fund for l in lots}):
        nav = navs[fund]
        kept: list[Realised] = []     # legs worth selling
        reach: list[Realised] = []    # long-term loss lots that only stand in front of useful ones (FIFO)
        for lot in sorted((l for l in lots if l.fund == fund), key=lambda l: l.buy_date):
            per_unit = cost_basis(lot, 1, nav) - nav
            if per_unit <= 0:
                break
            now = summarise(realised_this_year + trades + kept + reach)
            useful = now["taxable_ltcg"] + (0 if is_long_term(lot.buy_date, today) else now["stcg_after_setoff"])
            if useful <= 1:   # less than a rupee of gain left to cancel
                if now["stcg_after_setoff"] <= 1:
                    break
                reach += redeem_fifo([lot], fund, lot.units, today, nav)
                continue
            take = min(lot.units, useful / per_unit)
            kept += reach + redeem_fifo([lot], fund, take, today, nav)
            reach = []
            if take < lot.units:
                break
        if kept:
            plan.loss_harvest.append({"fund": fund, "units": round(sum(l.units for l in kept), 3),
                                      "loss": round(-sum(l.gain for l in kept)),
                                      "short_term": any(not l.long_term for l in kept)})
            trades += kept

    # 2) Gain harvesting: fill the remaining LTCG exemption with long-term gains.
    after_losses = summarise(realised_this_year + trades)
    headroom = LTCG_EXEMPTION - after_losses["ltcg_exemption_used"] - after_losses["taxable_ltcg"]
    headroom = max(headroom, 0)
    plan.exemption_headroom = round(headroom)
    loss_funds = {h["fund"] for h in plan.loss_harvest}
    for fund in sorted({l.fund for l in lots} - loss_funds):
        if headroom <= 1:
            break
        fund_lots = sorted((l for l in lots if l.fund == fund), key=lambda l: l.buy_date)
        nav, units, gain = navs[fund], 0.0, 0.0
        for lot in fund_lots:
            if not is_long_term(lot.buy_date, today) or headroom <= 1:
                break  # FIFO: can't reach later lots without selling this short-term one
            per_unit = nav - cost_basis(lot, 1, nav)
            if per_unit <= 0:
                take = lot.units  # long-term loss lot sits in front; selling it is fine
            else:
                take = min(lot.units, headroom / per_unit)
            units += take
            gain += per_unit * take
            headroom -= max(per_unit * take, 0)
            trades += redeem_fifo([lot], fund, take, today, nav)
            if take < lot.units:
                break
        if units > 0 and gain > 0:
            plan.gain_harvest.append({"fund": fund, "units": round(units, 3), "ltcg_booked": round(gain),
                                      "value": round(units * nav)})
    final = summarise(realised_this_year + trades)
    plan.tax_after = final["tax"]
    if plan.gain_harvest:
        plan.notes.append("Reinvest the gain-harvest proceeds the same day: your cost base resets higher, "
                          "so future tax falls. Your holding period restarts.")
    if plan.loss_harvest:
        plan.notes.append("Booked losses must be reported in the ITR filed by the due date to carry any "
                          "unused part forward.")
    if left_out:
        plan.notes.append("Left out because they are not taxed as equity funds: " + ", ".join(left_out) + ". Their gains "
                          "and losses are not in these figures. Use the Tax by fund type page for each sale.")
    plan.notes.append("Check exit loads, stamp duty and ELSS lock-ins before selling. Not investment advice.")
    return plan
