"""docs/index.html carries its own copy of the tax and harvesting rules. Run that copy against Python."""
import json
import random
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

from itr_copilot.compliance import decode_notice
from itr_copilot.fundtype import _RULES, is_equity, guess_fund_type
from itr_copilot.portfolio import Lot, Realised, harvest_plan
from itr_copilot.tax_engine import TaxProfile, compute_tax

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def block(name: str) -> str:
    return re.search(rf"/\*{name}\*/(.*?)/\*END-{name}\*/", PAGE, re.S).group(1)


def node(code: str, expr: str, data) -> list:
    script = f"{code}\nconst cs={json.dumps(data)};\nconsole.log(JSON.stringify(cs.map({expr})));"
    out = subprocess.run(["node", "-"], input=script, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-800:]
    return json.loads(out.stdout)


def test_page_tax_matches_python():
    rng = random.Random(4)
    edges = [0, 250_000, 400_000, 500_000, 1_200_000, 1_275_000, 1_285_000, 5_000_000, 5_075_000, 5_175_000, 10_080_000,
             20_100_000, 50_100_000]
    cases = []
    for _ in range(4000):
        c = {"salary": rng.choice([rng.choice(edges), rng.randrange(0, 60_000_000, 1000), rng.randrange(0, 2_000_000, 1000)]),
             "other": rng.choice([0, 0, rng.randrange(0, 900_000, 500)]), "age": rng.choice([30, 60, 82]),
             "stcg": rng.choice([0, 0, rng.randrange(0, 900_000, 500), rng.randrange(0, 30_000_000, 1000)]),
             "ltcg": rng.choice([0, 0, rng.randrange(0, 900_000, 500), rng.randrange(0, 30_000_000, 1000)]),
             "c80": rng.choice([0, 200_000]), "d80": rng.choice([0, 40_000]), "par": rng.choice([0, 40_000]),
             "parSr": rng.random() < .5, "home": rng.choice([0, 250_000]), "nps": rng.choice([0, 50_000]),
             "pt": rng.choice([0, 2_400]), "hra": rng.choice([0, 100_000])}
        c["hra"] = min(c["hra"], c["salary"])
        cases.append(c)
    js = node(block("TAX-ENGINE"), "c=>[tax(c,'old').total,tax(c,'new').total]", cases)
    for c, got in zip(cases, js):
        p = TaxProfile(age=c["age"], salary=c["salary"], other_income=c["other"], stcg_111a=c["stcg"], ltcg_112a=c["ltcg"],
                       sec_80c=c["c80"], sec_80d_self=c["d80"], sec_80d_parents=c["par"], parents_senior=c["parSr"],
                       home_loan_interest=c["home"], sec_80ccd_1b=c["nps"], professional_tax=c["pt"], hra_exemption=c["hra"])
        want = [compute_tax(p, "old").total_tax, compute_tax(p, "new").total_tax]
        assert all(abs(a - b) <= 10 for a, b in zip(got, want)), (c, got, want)   # Rs 10: ties round differently


def test_page_harvest_matches_python():
    rng, today, cases = random.Random(9), date(2026, 12, 25), []
    for _ in range(500):
        funds = ["A", "B", "C"][:rng.randint(1, 3)]
        lots = [{"fund": rng.choice(funds), "units": rng.randint(1, 3000), "buy": rng.randint(20, 300), "fmv": 0,
                 "date": date(rng.randint(2019, 2026), rng.randint(1, 11), rng.randint(1, 28)).isoformat()}
                for _ in range(rng.randint(1, 6))]
        done = [{"gain": rng.choice([0, 50_000, 300_000, -40_000]), "lt": lt} for lt in (False, True)]
        cases.append({"lots": lots, "nav": {f: rng.randint(20, 300) for f in funds}, "done": done})
    js = node(block("HARVEST-ENGINE"),
              "c=>{const r=harvestPlan(c.lots,c.nav,c.done,new Date(2026,11,25));return[r.before,r.after,r.headroom,r.loss.map(x=>[x[0],x[1]])]}",
              cases)
    for c, (before, after, room, loss) in zip(cases, js):
        lots = [Lot(x["fund"], x["units"], date.fromisoformat(x["date"]), x["buy"]) for x in c["lots"]]
        done = [Realised("x", 1, today, today, 0, g["gain"], g["lt"]) for g in c["done"]]
        p = harvest_plan(lots, c["nav"], today, done)
        assert abs(p.tax_before - before) <= 1 and abs(p.tax_after - after) <= 1 and abs(p.exemption_headroom - room) <= 1, c
        assert [(h["fund"], round(h["units"], 1)) for h in p.loss_harvest] == [(f, round(u, 1)) for f, u in loss], c


def test_page_asset_engine_is_the_tested_file():
    js = (ROOT / "web" / "asset_engine.js").read_text(encoding="utf-8")
    assert re.search(r"/\*ASSET-ENGINE\*/(.*?)/\*END-ASSET-ENGINE\*/", js, re.S).group(1).strip() == block("ASSET-ENGINE").strip()


def test_page_flags_the_same_non_equity_names():
    names = ["HDFC Liquid Fund", "SBI Gold Fund", "Parag Parikh Flexi Cap Fund", "Nifty 50 Index Fund", "ICICI Balanced Advantage",
             "Kotak Arbitrage Fund", "Motilal Oswal Nasdaq 100 FoF", "Axis ELSS Tax Saver", "HDFC Corporate Bond Fund",
             "SBI Conservative Hybrid", "UTI Aggressive Hybrid", "Bandhan Banking and PSU Debt"]
    js = node(block("HARVEST-ENGINE"), "looksOther", names)
    assert js == [not is_equity(guess_fund_type(n)) for n in names]
    assert len(_RULES) == 4   # a new rule in fundtype.py needs the page's word list updated too


def test_page_notice_matching_follows_python():
    keys = re.search(r"const NOTICES=.*", PAGE).group(0) + "\n" + re.search(r"const noticeKey=.*", PAGE).group(0)
    texts = ["Demand notice for Rs 1,56,000", "u/s143(1)(a)", "ref 11482", "Notice u/s 148", "143(1) intimation", "order 14.8.2025",
             "Section 156 demand of Rs 2,45,000", "ITBA/AST/S/143(2)/2026"]
    js = node(keys, "t=>noticeKey(t.replace(/\\s/g,''))||null", texts)
    assert js == [(decode_notice(t) or {}).get("section") for t in texts]
