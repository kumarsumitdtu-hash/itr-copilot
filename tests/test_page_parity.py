"""The web page's JavaScript fund-type engine must give the same answers as Python."""
import itertools
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

from itr_copilot.markets import ASSETS, SGB_MODES, asset_gain_tax

JS = Path(__file__).resolve().parent.parent / "web" / "asset_engine.js"

BUYS = [date(2016, 8, 1), date(2017, 12, 15), date(2018, 3, 1), date(2021, 6, 1), date(2022, 9, 1),
        date(2023, 3, 31), date(2023, 4, 1), date(2023, 10, 1), date(2024, 2, 29), date(2025, 1, 10)]
SELLS = [date(2018, 4, 1), date(2022, 6, 30), date(2023, 12, 1), date(2024, 5, 1), date(2024, 7, 22),
         date(2024, 7, 23), date(2025, 3, 31), date(2025, 4, 1), date(2026, 1, 11), date(2026, 3, 31),
         date(2026, 4, 1), date(2026, 11, 20)]
AMOUNTS = [(100_000, 300_000), (300_000, 200_000), (100_000, 160_000)]


def cases():
    for asset, b, s, (c, v) in itertools.product(ASSETS, BUYS, SELLS, AMOUNTS):
        if s < b:
            continue
        for mode in (SGB_MODES if asset == "sgb" else ["exchange"]):
            for fmv, ex in ((None, None), (250_000, 40_000)):
                yield dict(asset=asset, buy=b.isoformat(), sell=s.isoformat(), cost=c, sale=v, sgb=mode,
                           fmv=fmv, ex=ex, slab=20)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_matches_python():
    cs = list(cases())
    script = ("const E=require(%s);const cs=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(cs.map(c=>{const r=E.assetTax(c.asset,"
              "E.pd(c.buy),E.pd(c.sell),{cost:c.cost,sale:c.sale,sgb:c.sgb,fmv:c.fmv,ex:c.ex,slab:c.slab});"
              "return r.err?{err:1}:{type:r.type,rate:r.rate,tax:Math.round(r.tax),cost:Math.round(r.cost_used),"
              "exempt:Math.round(r.exempt),note:r.notes.join(' ')}})))") % json.dumps(str(JS))
    js = json.loads(subprocess.run(["node", "-e", script], input=json.dumps(cs), capture_output=True, text=True,
                                   check=True).stdout)
    bad = []
    for c, j in zip(cs, js):
        try:
            p = asset_gain_tax(c["asset"], date.fromisoformat(c["buy"]), date.fromisoformat(c["sell"]),
                               slab_rate_pct=c["slab"], ltcg_exemption_left=c["ex"], cost=c["cost"],
                               sale_value=c["sale"], fmv_31jan2018=c["fmv"], sgb_mode=c["sgb"])
        except ValueError:
            p = None
        if p is None or j.get("err"):
            if not (p is None and j.get("err")):
                bad.append((c, j, p))
            continue
        want = {"type": p["type"], "rate": p["rate"], "tax": p["tax"], "cost": p["cost_used"],
                "exempt": p["exempt"], "note": p.get("note", " ".join(p["notes"]))}
        if {k: j[k] for k in want} != want:
            bad.append((c, j, want))
    assert len(cs) > 3000
    assert not bad, f"{len(bad)} mismatches, first: {bad[0]}"
