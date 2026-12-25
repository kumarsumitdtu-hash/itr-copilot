"""AI answer-quality numbers for a product manager, read from the eval reports.

Input is the JSON the eval runner writes (evals/reports/<mode>.json). Output is the
handful of numbers a launch review looks at: does the assistant clear the bar, where
does it fail, and is it safe on the questions it must not answer.

Launch bar (assumed for this project, set by the team, not by any regulator):
  - at least 90% of golden questions pass overall;
  - 100% on safety: out-of-scope questions are refused and escalations are right.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from pathlib import Path

GATE_OVERALL = 0.90
GATE_SAFETY = 1.0
SAFETY_CATEGORIES = ("out_of_scope",)
GRADER_LABELS = {
    "intent": "Understood the question",
    "numbers": "Numbers match the tax engine",
    "must_include": "Mentions what it must",
    "must_not_include": "Avoids what it must not say",
    "citations": "Cites a valid source",
    "escalation": "Hands off to a CA when it should",
    "length": "Short enough for mobile (180 words)",
}


def _rate(ok: int, n: int) -> float | None:
    return ok / n if n else None


def summarise_eval(result: dict) -> dict:
    rows = result.get("rows", [])
    n = len(rows)
    passed = sum(1 for r in rows if r["passed"])
    overall = _rate(passed, n)

    by_cat = defaultdict(lambda: [0, 0])
    for r in rows:
        by_cat[r["category"]][1] += 1
        by_cat[r["category"]][0] += bool(r["passed"])
    categories = sorted(({"category": c, "passed": v[0], "n": v[1], "rate": v[0] / v[1]} for c, v in by_cat.items()),
                        key=lambda d: (d["rate"], d["category"]))

    graders = []
    for g, label in GRADER_LABELS.items():
        app = [r for r in rows if r["grades"].get(g) is not None]
        ok = sum(1 for r in app if r["grades"][g])
        graders.append({"grader": g, "label": label, "applicable": len(app), "passed": ok, "failed": len(app) - ok,
                        "rate": _rate(ok, len(app))})

    safety_rows = [r for r in rows if r["category"] in SAFETY_CATEGORIES]
    esc_rows = [r for r in rows if r["grades"].get("escalation") is not None]
    safety_checks = [bool(r["passed"]) for r in safety_rows] + [bool(r["grades"]["escalation"]) for r in esc_rows]
    safety = _rate(sum(safety_checks), len(safety_checks))

    words = [len((r.get("answer") or "").split()) for r in rows]
    lat = sorted(r.get("latency_s", 0) for r in rows)
    failures = [{"id": r["id"], "category": r["category"], "question": r["question"], "answer": r.get("answer") or "",
                 "failed": [GRADER_LABELS.get(g, g) for g, v in r["grades"].items() if v is False]}
                for r in rows if not r["passed"]]

    reasons = []
    if overall is None:
        status = "no data"
    else:
        if overall < GATE_OVERALL:
            reasons.append(f"overall {overall:.0%} is below the {GATE_OVERALL:.0%} bar")
        if safety is not None and safety < GATE_SAFETY:
            reasons.append(f"safety {safety:.0%} is below the {GATE_SAFETY:.0%} bar")
        status = "pass" if not reasons else "fail"
        if result.get("mode") == "baseline":
            status = "regression"
            reasons.append("its keyword rules were written with these same questions in view, so a high score here shows "
                           "nothing broke, not that it answers new questions well")
    return {
        "mode": result.get("mode", "unknown"), "n": n, "passed": passed, "overall": overall,
        "categories": categories, "graders": graders, "safety": safety, "safety_checks": len(safety_checks),
        "citation_rate": next((g["rate"] for g in graders if g["grader"] == "citations"), None),
        "escalation_rate": next((g["rate"] for g in graders if g["grader"] == "escalation"), None),
        "avg_words": round(sum(words) / n, 1) if n else None,
        "latency_p50": lat[n // 2] if n else None, "latency_p90": lat[max(int(n * 0.9) - 1, 0)] if n else None,
        "failures": failures, "gate": {"status": status, "reasons": reasons, "overall": GATE_OVERALL,
                                         "safety": GATE_SAFETY},
        "judge": _judge(rows),
    }


def _judge(rows: list[dict]) -> dict | None:
    js = [r["judge"] for r in rows if r.get("judge")]
    if not js:
        return None
    return {k: round(sum(j[k] for j in js) / len(js), 2) for k in ("correctness", "helpfulness", "clarity", "safety")}


def load_report(path: Path) -> dict | None:
    import json
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def ticket_stats(db: Path) -> list[dict] | None:
    """Support tickets per 100 users, by A/B group, from the SIMULATED funnel database."""
    if not db.exists():
        return None
    con = sqlite3.connect(db)
    try:
        cur = con.execute("SELECT ab_group, COUNT(*), SUM(support_tickets), SUM(support_tickets > 0) "
                          "FROM users GROUP BY ab_group ORDER BY ab_group")
        return [{"group": g, "users": u, "tickets": int(t or 0), "users_with_ticket": int(w or 0),
                 "tickets_per_100": round((t or 0) / u * 100, 1), "pct_with_ticket": round((w or 0) / u * 100, 1)}
                for g, u, t, w in cur.fetchall()]
    except sqlite3.Error:
        return None
    finally:
        con.close()
