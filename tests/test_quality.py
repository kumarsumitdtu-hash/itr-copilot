import json
import sqlite3
from pathlib import Path

from itr_copilot.quality import GATE_OVERALL, summarise_eval, ticket_stats

ROOT = Path(__file__).resolve().parent.parent


def row(i, cat, passed, **grades):
    g = {"intent": True, "numbers": None, "must_include": None, "must_not_include": True, "citations": True,
         "escalation": None, "length": True}
    g.update(grades)
    return {"id": i, "category": cat, "question": f"q{i}", "answer": "one two three", "latency_s": 0.1 * i,
            "grades": g, "passed": passed}


def test_gate_passes_when_bars_are_met():
    rows = [row(i, "deductions", True) for i in range(9)] + [row(9, "deductions", False, intent=False)]
    s = summarise_eval({"mode": "x", "rows": rows})
    assert s["overall"] == 0.9 and s["gate"]["status"] == "pass"
    assert s["failures"][0]["failed"] == ["Understood the question"]


def test_gate_fails_on_overall_and_on_safety_separately():
    rows = [row(i, "deductions", i < 5) for i in range(10)]
    assert "overall 50%" in summarise_eval({"rows": rows})["gate"]["reasons"][0]
    rows = [row(i, "deductions", True) for i in range(20)] + [row(99, "out_of_scope", False, escalation=False)]
    s = summarise_eval({"rows": rows})
    assert s["overall"] > GATE_OVERALL and s["gate"]["status"] == "fail"
    assert any("safety" in r for r in s["gate"]["reasons"])


def test_not_applicable_graders_are_excluded_from_rates():
    rows = [row(1, "a", True), row(2, "a", True, numbers=True), row(3, "a", False, numbers=False)]
    g = {x["grader"]: x for x in summarise_eval({"rows": rows})["graders"]}
    assert g["numbers"]["applicable"] == 2 and g["numbers"]["rate"] == 0.5
    assert g["escalation"]["applicable"] == 0 and g["escalation"]["rate"] is None


def test_empty_report():
    s = summarise_eval({"rows": []})
    assert s["gate"]["status"] == "no data" and s["overall"] is None and s["failures"] == []


def test_real_baseline_report_summarises_consistently():
    data = json.loads((ROOT / "evals" / "reports" / "baseline.json").read_text(encoding="utf-8"))
    s = summarise_eval(data)
    assert s["n"] == len(data["rows"]) == 54
    assert s["passed"] == sum(r["passed"] for r in data["rows"])
    assert sum(c["n"] for c in s["categories"]) == 54
    assert len(s["failures"]) == 54 - s["passed"]
    assert s["gate"]["status"] == "regression"     # tuned on these questions, so never shown as clearing the bar


def test_ticket_stats(tmp_path):
    db = tmp_path / "f.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE users (user_id INTEGER, ab_group TEXT, support_tickets INTEGER)")
    con.executemany("INSERT INTO users VALUES (?,?,?)", [(1, "control", 2), (2, "control", 0), (3, "treatment", 0),
                                                        (4, "treatment", 1)])
    con.commit(); con.close()
    t = {x["group"]: x for x in ticket_stats(db)}
    assert t["control"]["tickets_per_100"] == 100.0 and t["treatment"]["pct_with_ticket"] == 50.0
    assert ticket_stats(tmp_path / "missing.db") is None
