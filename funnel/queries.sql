-- ITR filing funnel analysis (SQLite dialect; ports to Postgres/BigQuery with minor changes).
-- Each query starts with "-- name: <id>" so funnel/analyze.py can run it by name.

-- name: overall_funnel
-- Users reaching each step, step-to-step and top-of-funnel conversion.
-- Users without capital gains never see that step, so its denominator is CG users only.
WITH reached AS (
  SELECT e.step, s.step_order, COUNT(DISTINCT e.user_id) AS users
  FROM events e JOIN steps s USING (step)
  WHERE e.step <> 'capital_gains_completed'   -- conditional step, analysed separately
  GROUP BY e.step, s.step_order
)
SELECT step,
       users,
       ROUND(100.0 * users / LAG(users) OVER (ORDER BY step_order), 1) AS step_conv_pct,
       ROUND(100.0 * users / FIRST_VALUE(users) OVER (ORDER BY step_order), 1) AS from_top_pct
FROM reached
ORDER BY step_order;

-- name: cg_funnel_by_platform
-- Capital-gains users only: where do they drop, and does platform matter?
WITH cg_users AS (
  SELECT user_id, platform FROM users WHERE user_type IN ('salaried_cg', 'freelancer')
),
flags AS (
  SELECT c.user_id, c.platform,
         MAX(e.step = 'income_reviewed')          AS reached_cg_step,
         MAX(e.step = 'capital_gains_completed')  AS completed_cg,
         MAX(e.step = 'return_filed')             AS filed
  FROM cg_users c LEFT JOIN events e USING (user_id)
  GROUP BY c.user_id, c.platform
)
SELECT platform,
       SUM(reached_cg_step) AS reached_cg_step,
       SUM(completed_cg)    AS completed_cg,
       ROUND(100.0 * SUM(completed_cg) / SUM(reached_cg_step), 1) AS cg_step_conv_pct,
       ROUND(100.0 * SUM(filed) / SUM(reached_cg_step), 1)        AS filed_pct_of_reached
FROM flags
GROUP BY platform
ORDER BY cg_step_conv_pct;

-- name: biggest_leaks
-- Absolute users lost at each step: the "size of the prize" view.
WITH reached AS (
  SELECT s.step_order, e.step, COUNT(DISTINCT e.user_id) AS users
  FROM events e JOIN steps s USING (step)
  WHERE e.step <> 'capital_gains_completed'
  GROUP BY 1, 2
),
prev AS (
  SELECT step, users,
         LAG(users) OVER (ORDER BY step_order) AS prev_users
  FROM reached
)
SELECT step AS drop_before_step,
       prev_users - users AS users_lost,
       ROUND(100.0 * (prev_users - users) / prev_users, 1) AS loss_pct
FROM prev
WHERE prev_users IS NOT NULL
ORDER BY users_lost DESC
LIMIT 5;

-- name: filed_not_verified
-- Filed but never e-verified: these returns count as NOT filed after 30 days.
SELECT u.platform,
       COUNT(*) AS filed,
       SUM(v.user_id IS NULL) AS not_verified,
       ROUND(100.0 * SUM(v.user_id IS NULL) / COUNT(*), 1) AS not_verified_pct
FROM events f
JOIN users u USING (user_id)
LEFT JOIN events v ON v.user_id = f.user_id AND v.step = 'e_verified'
WHERE f.step = 'return_filed'
GROUP BY u.platform
ORDER BY not_verified_pct DESC;

-- name: segment_conversion
-- Landing -> e-verified by segment (new vs returning, channel).
SELECT CASE u.is_returning WHEN 1 THEN 'returning' ELSE 'new' END AS user_kind,
       u.channel,
       COUNT(*) AS users,
       ROUND(100.0 * SUM(v.user_id IS NOT NULL) / COUNT(*), 1) AS end_to_end_pct
FROM users u
LEFT JOIN events v ON v.user_id = u.user_id AND v.step = 'e_verified'
GROUP BY 1, 2
ORDER BY 1, end_to_end_pct DESC;

-- name: weekly_prefill_success
-- Pre-fill import success by week. Watch the last week of July.
WITH pan AS (
  SELECT user_id, event_time FROM events WHERE step = 'pan_verified'
)
SELECT strftime('%Y-%m-%d', date(p.event_time, 'weekday 1', '-7 days')) AS week_start,
       COUNT(*) AS pan_verified,
       ROUND(100.0 * SUM(pf.user_id IS NOT NULL) / COUNT(*), 1) AS prefill_success_pct
FROM pan p
LEFT JOIN events pf ON pf.user_id = p.user_id AND pf.step = 'prefill_imported'
WHERE p.event_time BETWEEN '2026-06-01' AND '2026-08-31'
GROUP BY 1
ORDER BY 1;

-- name: monthly_cohorts
-- Arrival-month cohorts: share that ends up e-verified, and median-ish time to file (hours).
WITH f AS (
  SELECT u.user_id, strftime('%Y-%m', u.first_seen) AS cohort,
         (julianday(r.event_time) - julianday(u.first_seen)) * 24 AS hours_to_file,
         v.user_id IS NOT NULL AS verified
  FROM users u
  LEFT JOIN events r ON r.user_id = u.user_id AND r.step = 'return_filed'
  LEFT JOIN events v ON v.user_id = u.user_id AND v.step = 'e_verified'
),
ranked AS (
  SELECT cohort, hours_to_file,
         ROW_NUMBER() OVER (PARTITION BY cohort ORDER BY hours_to_file) AS rn,
         COUNT(hours_to_file) OVER (PARTITION BY cohort) AS n
  FROM f WHERE hours_to_file IS NOT NULL
)
SELECT f.cohort,
       COUNT(*) AS users,
       ROUND(100.0 * SUM(f.verified) / COUNT(*), 1) AS verified_pct,
       (SELECT ROUND(hours_to_file, 1) FROM ranked r WHERE r.cohort = f.cohort AND r.rn = (r.n + 1) / 2) AS median_hours_to_file
FROM f
GROUP BY f.cohort
ORDER BY f.cohort;

-- name: ab_summary
-- Experiment readout input: users assigned at the capital-gains step, 1-31 July.
SELECT u.ab_group,
       COUNT(*) AS assigned,
       SUM(cg.user_id IS NOT NULL) AS completed_cg,
       SUM(fl.user_id IS NOT NULL) AS filed,
       SUM(u.support_tickets > 0) AS users_with_ticket,
       ROUND(AVG((julianday(cg.event_time) - julianday(ir.event_time)) * 24 * 60), 1) AS avg_minutes_on_cg_step
FROM users u
LEFT JOIN events ir ON ir.user_id = u.user_id AND ir.step = 'income_reviewed'
LEFT JOIN events cg ON cg.user_id = u.user_id AND cg.step = 'capital_gains_completed'
LEFT JOIN events fl ON fl.user_id = u.user_id AND fl.step = 'return_filed'
WHERE u.ab_group IS NOT NULL
GROUP BY u.ab_group
ORDER BY u.ab_group;

-- name: ab_by_platform
-- Heterogeneous effect check: is the lift concentrated on mobile?
SELECT u.platform, u.ab_group, COUNT(*) AS assigned,
       ROUND(100.0 * SUM(cg.user_id IS NOT NULL) / COUNT(*), 1) AS cg_completion_pct
FROM users u
LEFT JOIN events cg ON cg.user_id = u.user_id AND cg.step = 'capital_gains_completed'
WHERE u.ab_group IS NOT NULL
GROUP BY 1, 2
ORDER BY 1, 2;

-- name: user_summary
-- One row per user with the furthest step reached: pivot-ready for Excel / Google Sheets.
WITH furthest AS (
  SELECT e.user_id, MAX(s.step_order) AS max_step_order
  FROM events e JOIN steps s USING (step)
  GROUP BY e.user_id
)
SELECT u.*, f.max_step_order, s.step AS furthest_step
FROM users u
LEFT JOIN furthest f USING (user_id)
LEFT JOIN steps s ON s.step_order = f.max_step_order;
