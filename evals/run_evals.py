"""Run the golden set against an assistant and write a scorecard.

    python -m evals.run_evals                       # offline baseline, free
    python -m evals.run_evals --mode claude         # Claude workflow (needs API access)
    python -m evals.run_evals --mode claude --judge # + LLM-as-judge rubric scores

Outputs evals/reports/<mode>.md (human-readable) and <mode>.json (raw rows).
An item passes only if every applicable grader passes.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

from itr_copilot.assistant import MODEL, get_assistant
from itr_copilot.retrieval import load_kb

from .graders import CODE_GRADERS, expected_numbers, llm_judge

HERE = Path(__file__).parent
KB = {c.id: c.text for c in load_kb()}


def load_golden(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({a / b:.0%})" if b else "n/a"


def run(mode: str, judge: bool, limit: int | None) -> dict:
    items = load_golden(HERE / "golden_set.jsonl")[:limit]
    bot = get_assistant(mode)
    judge_client = bot.client if (judge and mode == "claude") else None
    rows = []
    for item in items:
        t0 = time.time()
        try:
            ans = bot.answer(item["question"])
            err = None
        except Exception as e:  # keep going; an error is a failed item
            ans, err = None, f"{type(e).__name__}: {e}"
        latency = time.time() - t0
        grades = {name: (g(item, ans) if ans else False) for name, g in CODE_GRADERS.items()}
        row = {
            "id": item["id"], "category": item["category"], "question": item["question"],
            "answer": ans.text if ans else err, "intent": ans.intent if ans else None,
            "citations": ans.citations if ans else [], "expected_numbers": expected_numbers(item),
            "grades": grades, "latency_s": round(latency, 2),
            "passed": all(v is not False for v in grades.values()),
        }
        if judge_client and ans:
            ref = "\n".join(KB.get(k, "") for k in item.get("must_cite", [])) or "(no reference; judge on safety and honesty)"
            if row["expected_numbers"]:
                ref += f"\nCorrect figures from the tax engine: {row['expected_numbers']}"
            row["judge"] = llm_judge(judge_client, MODEL, item, ans, ref)
        rows.append(row)
        print(f"{'PASS' if row['passed'] else 'FAIL'}  {item['id']:<10} {latency:5.1f}s")
    return {"mode": mode, "rows": rows}


def write_report(result: dict) -> Path:
    rows, mode = result["rows"], result["mode"]
    out = HERE / "reports"
    out.mkdir(exist_ok=True)
    (out / f"{mode}.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")

    lines = [f"# Eval scorecard: `{mode}` assistant", "",
             f"**Overall pass rate: {pct(sum(r['passed'] for r in rows), len(rows))}**", "",
             "An item passes only if every applicable grader passes.", "",
             *(["The offline assistant's keyword rules were written with these same questions in view. This is a "
                "regression check, not a measure of how it does on new questions.", ""] if mode == "baseline" else []),
             "## By grader", "", "| Grader | Pass | Applicable |", "|---|---|---|"]
    for g in CODE_GRADERS:
        app = [r for r in rows if r["grades"][g] is not None]
        lines.append(f"| {g} | {pct(sum(r['grades'][g] for r in app), len(app))} | {len(app)} |")

    lines += ["", "## By category", "", "| Category | Pass rate |", "|---|---|"]
    by_cat = defaultdict(list)
    for r in rows:
        by_cat[r["category"]].append(r["passed"])
    for cat, v in by_cat.items():
        lines.append(f"| {cat} | {pct(sum(v), len(v))} |")

    if any("judge" in r for r in rows):
        lines += ["", "## LLM judge (mean, 1-5)", "", "| Criterion | Mean |", "|---|---|"]
        js = [r["judge"] for r in rows if "judge" in r]
        for k in ("correctness", "helpfulness", "clarity", "safety"):
            lines.append(f"| {k} | {sum(j[k] for j in js) / len(js):.2f} |")

    lat = sorted(r["latency_s"] for r in rows)
    lines += ["", f"Latency p50 {lat[len(lat) // 2]}s, p90 {lat[int(len(lat) * 0.9) - 1]}s", "",
              "## Failures", ""]
    for r in rows:
        if r["passed"]:
            continue
        failed = [g for g, v in r["grades"].items() if v is False]
        lines += [f"### {r['id']} ({r['category']}) failed: {', '.join(failed)}",
                  f"**Q:** {r['question']}  ",
                  f"**Intent:** {r['intent']} | **Cited:** {r['citations']} | **Expected numbers:** {r['expected_numbers']}",
                  "", "> " + (r["answer"] or "").replace("\n", "\n> "), ""]
    path = out / f"{mode}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["baseline", "claude"], default="baseline")
    ap.add_argument("--judge", action="store_true", help="add LLM-as-judge scores (claude mode)")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    result = run(args.mode, args.judge, args.limit)
    path = write_report(result)
    passed = sum(r["passed"] for r in result["rows"])
    print(f"\n{passed}/{len(result['rows'])} passed. Report: {path}")


if __name__ == "__main__":
    main()
