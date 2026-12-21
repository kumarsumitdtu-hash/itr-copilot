from itr_copilot.compliance import CHECKLIST, prefiling_check

CLEAN = {"salary": 1_000_000, "tds_credit": 100_000}


def _all(v=True):
    return {k: v for k in CHECKLIST}


def test_clean_return_with_everything_confirmed_scores_100():
    r = prefiling_check(CLEAN, CLEAN, _all())
    assert r["score"] == 100 and r["grade"] == "Ready to file" and r["issues"] == []


def test_ais_mismatch_costs_points_by_severity_and_is_listed_first():
    ais = {**CLEAN, "securities_sale": 350_000, "fd_interest": 20_000}
    r = prefiling_check(ais, CLEAN, _all())
    # securities_sale is always high (25); fd_interest gap 20,000 is medium (10)
    assert r["score"] == 65 and r["points_lost"]["ais"] == 35
    assert r["issues"][0]["severity"] == "high" and "Shares and MF sale" in r["issues"][0]["title"]
    assert r["ais"]["risk"] == "high"


def test_unchecked_items_cost_their_weight():
    a = _all()
    a["ais_reviewed"] = False
    a["everify_planned"] = False
    r = prefiling_check(CLEAN, CLEAN, a)
    assert r["score"] == 100 - 15 - 10 and len(r["issues"]) == 2
    assert r["issues"][0]["fix"]


def test_items_that_do_not_apply_are_not_penalised():
    a = _all(False)
    r = prefiling_check(CLEAN, CLEAN, a)           # no sales in AIS, no foreign assets
    skipped = {"cg_cost", "foreign_disclosed"}
    assert r["points_lost"]["checklist"] == sum(v[1] for k, v in CHECKLIST.items() if k not in skipped)
    r2 = prefiling_check(CLEAN, CLEAN, a, has_sales=True, has_foreign=True)
    assert r2["points_lost"]["checklist"] == sum(v[1] for v in CHECKLIST.values())


def test_score_never_negative_and_ais_loss_capped():
    ais = {"salary": 5_000_000, "securities_sale": 1_000_000, "dividends": 100_000, "fd_interest": 100_000,
           "savings_interest": 100_000, "tds_credit": 0}
    r = prefiling_check(ais, {"tds_credit": 900_000}, _all(False), has_foreign=True)
    assert r["score"] == 0 and r["points_lost"]["ais"] == 60 and r["grade"] == "Not ready to file"


def test_grade_bands():
    a = _all()
    a["ais_reviewed"] = False          # 85
    assert prefiling_check(CLEAN, CLEAN, a)["grade"] == "Ready to file"
    a["right_form"] = False            # 75
    assert prefiling_check(CLEAN, CLEAN, a)["grade"] == "Fix a few things first"
