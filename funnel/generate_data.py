"""Generate a synthetic ITR-filing funnel for filing season AY 2026-27.

This is SIMULATED data (no real ClearTax data). Drop-off patterns are planted
so the analysis has something realistic to find:
  * Capital-gains users drop sharply at the capital-gains schedule, worse on mobile.
  * A chunk of users file but never e-verify (return treated as not filed).
  * Pre-fill import fails more often in the last week of July (portal load).
  * Returning users convert better than new users.
  * A/B test (1-31 Jul): "AI capital-gains helper" (auto-import broker/CAS
    statement + plain-English explainer) vs control, on users who reach the
    capital-gains step.

Writes funnel/data/itr_funnel.db (SQLite) plus users.csv / events.csv for
spreadsheet pivots.

    python -m funnel.generate_data --users 60000 --seed 7
"""

from __future__ import annotations

import argparse
import csv
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).parent / "data"

STEPS = [
    "landing_viewed", "signup_completed", "pan_verified", "prefill_imported", "income_reviewed",
    "capital_gains_completed", "deductions_reviewed", "tax_summary_viewed", "payment_completed",
    "return_filed", "e_verified",
]

# Base probability of moving from the previous step to this one.
BASE = {
    "signup_completed": 0.62, "pan_verified": 0.90, "prefill_imported": 0.86, "income_reviewed": 0.92,
    "capital_gains_completed": 0.58, "deductions_reviewed": 0.93, "tax_summary_viewed": 0.95,
    "payment_completed": 0.90, "return_filed": 0.96, "e_verified": 0.84,
}
SEASON_START = datetime(2026, 4, 1)
SEASON_END = datetime(2026, 9, 15)
EXP_START, EXP_END = datetime(2026, 7, 1), datetime(2026, 7, 31, 23, 59)


def pick(rng, weights: dict):
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def arrival_date(rng) -> datetime:
    # Arrivals ramp up towards the 31 July due date, small tail after.
    while True:
        d = SEASON_START + timedelta(days=rng.random() * (SEASON_END - SEASON_START).days)
        weight = 0.15 + (0.85 if datetime(2026, 7, 1) <= d <= datetime(2026, 7, 31) else 0) \
            + (0.35 if datetime(2026, 6, 15) <= d < datetime(2026, 7, 1) else 0)
        if rng.random() < weight:
            return d + timedelta(seconds=rng.randint(0, 86_399))


def step_prob(step: str, u: dict, t: datetime) -> float:
    p = BASE[step]
    if u["is_returning"]:
        p += {"signup_completed": 0.20, "pan_verified": 0.05}.get(step, 0.02)
    if step == "prefill_imported" and datetime(2026, 7, 24) <= t <= datetime(2026, 7, 31, 23, 59):
        p -= 0.12  # portal slowdown in the final week
    if step == "capital_gains_completed":
        p += {"web": 0.10, "android": -0.06, "ios": -0.02}[u["platform"]]
        if u["user_type"] == "freelancer":
            p -= 0.05
        if u["ab_group"] == "treatment":
            p += 0.045  # planted lift from the AI capital-gains helper
    if step == "payment_completed" and u["user_type"] == "salaried_simple":
        p = 0.985  # free plan: "payment" is just a confirm screen
    if step == "e_verified" and u["platform"] == "web":
        p += 0.04
    if u["channel"] == "paid_social" and step in ("signup_completed", "pan_verified"):
        p -= 0.08
    return max(0.01, min(p, 0.995))


def simulate(n_users: int, seed: int):
    rng = random.Random(seed)
    users, events = [], []
    for uid in range(1, n_users + 1):
        u = {
            "user_id": uid,
            "platform": pick(rng, {"android": 0.55, "ios": 0.15, "web": 0.30}),
            "channel": pick(rng, {"organic": 0.40, "paid_social": 0.25, "referral": 0.15, "employer_partner": 0.20}),
            "user_type": pick(rng, {"salaried_simple": 0.55, "salaried_cg": 0.30, "freelancer": 0.15}),
            "city_tier": pick(rng, {"tier1": 0.5, "tier2": 0.35, "tier3": 0.15}),
            "is_returning": int(rng.random() < 0.38),
            "ab_group": None,
        }
        t = arrival_date(rng)
        u["first_seen"] = t.isoformat(sep=" ")
        has_cg = u["user_type"] != "salaried_simple"
        events.append((uid, "landing_viewed", t.isoformat(sep=" ")))
        tickets = 0
        for step in STEPS[1:]:
            if step == "capital_gains_completed" and not has_cg:
                continue  # schedule not shown to users without gains
            if step == "capital_gains_completed" and EXP_START <= t <= EXP_END:
                u["ab_group"] = "treatment" if rng.random() < 0.5 else "control"
            gap = rng.expovariate(1 / (25 * 60)) if step != "e_verified" else rng.expovariate(1 / (36 * 3600))
            if step == "capital_gains_completed":
                # Control users spend longer on the CG schedule; treatment auto-imports.
                gap = rng.expovariate(1 / ((14 if u["ab_group"] == "treatment" else 22) * 60))
                if rng.random() < (0.05 if u["ab_group"] == "treatment" else 0.08):
                    tickets += 1
            t = t + timedelta(seconds=gap)
            if rng.random() > step_prob(step, u, t):
                break
            events.append((uid, step, t.isoformat(sep=" ")))
        u["support_tickets"] = tickets
        users.append(u)
    return users, events


def write(users, events):
    DATA.mkdir(parents=True, exist_ok=True)
    db = DATA / "itr_funnel.db"
    db.unlink(missing_ok=True)
    con = sqlite3.connect(db)
    con.executescript("""
        CREATE TABLE users (user_id INTEGER PRIMARY KEY, first_seen TEXT, platform TEXT, channel TEXT,
            user_type TEXT, city_tier TEXT, is_returning INTEGER, ab_group TEXT, support_tickets INTEGER);
        CREATE TABLE events (user_id INTEGER, step TEXT, event_time TEXT);
        CREATE TABLE steps (step TEXT PRIMARY KEY, step_order INTEGER);
    """)
    cols = ["user_id", "first_seen", "platform", "channel", "user_type", "city_tier", "is_returning",
            "ab_group", "support_tickets"]
    con.executemany(f"INSERT INTO users VALUES ({','.join('?' * len(cols))})", [[u[c] for c in cols] for u in users])
    con.executemany("INSERT INTO events VALUES (?,?,?)", events)
    con.executemany("INSERT INTO steps VALUES (?,?)", [(s, i + 1) for i, s in enumerate(STEPS)])
    con.execute("CREATE INDEX ix_events ON events(user_id, step)")
    con.commit()
    con.close()
    with open(DATA / "users.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows([[u[c] for c in cols] for u in users])
    with open(DATA / "events.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["user_id", "step", "event_time"])
        w.writerows(events)
    return db


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=60_000)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    users, events = simulate(a.users, a.seed)
    db = write(users, events)
    print(f"Wrote {len(users):,} users and {len(events):,} events to {db}")


if __name__ == "__main__":
    main()
