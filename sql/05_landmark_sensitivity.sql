-- Same last-draw check at 24, 48, and 72 hours.
-- The cohort is rebuilt at each landmark: still in the hospital, alive, age 18 or older.
-- A lab counts as drawn when charttime is at or before that landmark, and as stored
-- when storetime is at or before that same landmark. The 48 hour row should match
-- the last window in summary_timing_shift.

CREATE OR REPLACE TABLE sensitivity_review AS
WITH landmark_grid AS (
  SELECT * FROM (VALUES (24), (48), (72)) AS g(landmark_hours)
),
stays AS (
  SELECT
    a.subject_id,
    a.hadm_id,
    p.anchor_age,
    a.admittime,
    a.dischtime,
    a.deathtime,
    g.landmark_hours,
    a.admittime + (g.landmark_hours * INTERVAL 1 HOUR) AS landmark_time
  FROM admissions AS a
  INNER JOIN patients AS p
    ON a.subject_id = p.subject_id
  CROSS JOIN landmark_grid AS g
),
included AS (
  SELECT
    subject_id,
    hadm_id,
    landmark_hours,
    landmark_time
  FROM stays
  WHERE anchor_age IS NOT NULL
    AND anchor_age >= 18
    AND dischtime IS NOT NULL
    AND dischtime > landmark_time
    AND (deathtime IS NULL OR deathtime > landmark_time)
),
scoped AS (
  SELECT
    i.landmark_hours,
    i.hadm_id,
    m.lab_name,
    le.labevent_id,
    le.charttime,
    le.storetime,
    le.valuenum,
    CAST(le.charttime AS DATE) AS chart_date
  FROM included AS i
  INNER JOIN labevents AS le
    ON le.hadm_id = i.hadm_id
  INNER JOIN lab_map AS m
    ON m.itemid = le.itemid
  WHERE le.charttime IS NOT NULL
    AND le.charttime <= i.landmark_time
),
day_values AS (
  SELECT
    landmark_hours,
    hadm_id,
    lab_name,
    chart_date,
    COUNT(DISTINCT valuenum) AS same_day_n_values
  FROM scoped
  GROUP BY landmark_hours, hadm_id, lab_name, chart_date
),
ranked AS (
  SELECT
    s.landmark_hours,
    s.hadm_id,
    s.lab_name,
    s.labevent_id,
    s.charttime,
    s.storetime,
    s.valuenum,
    d.same_day_n_values,
    ROW_NUMBER() OVER (
      PARTITION BY s.landmark_hours, s.hadm_id, s.lab_name
      ORDER BY s.charttime DESC, s.labevent_id DESC
    ) AS rn_desc
  FROM scoped AS s
  INNER JOIN day_values AS d
    ON d.landmark_hours = s.landmark_hours
   AND d.hadm_id = s.hadm_id
   AND d.lab_name = s.lab_name
   AND d.chart_date = s.chart_date
),
last_draw AS (
  SELECT
    landmark_hours,
    hadm_id,
    lab_name,
    labevent_id,
    charttime,
    storetime,
    valuenum,
    same_day_n_values
  FROM ranked
  WHERE rn_desc = 1
),
roster AS (
  SELECT
    i.subject_id,
    i.hadm_id,
    i.landmark_hours,
    i.landmark_time,
    labs.lab_name
  FROM included AS i
  CROSS JOIN (SELECT lab_name FROM lab_map) AS labs
)
SELECT
  r.subject_id,
  r.hadm_id,
  r.landmark_hours,
  r.landmark_time,
  r.lab_name,
  d.labevent_id,
  d.storetime,
  d.valuenum,
  d.same_day_n_values,
  CASE
    WHEN d.labevent_id IS NULL THEN 'no_record'
    WHEN d.storetime IS NULL OR d.storetime > r.landmark_time THEN 'drawn_not_reported'
    WHEN d.same_day_n_values > 1 THEN 'conflicting_same_day'
    ELSE 'available'
  END AS status
FROM roster AS r
LEFT JOIN last_draw AS d
  ON d.landmark_hours = r.landmark_hours
 AND d.hadm_id = r.hadm_id
 AND d.lab_name = r.lab_name;

CREATE OR REPLACE TABLE summary_landmark_sensitivity AS
SELECT
  landmark_hours,
  COUNT(DISTINCT hadm_id) AS n_included,
  COUNT(DISTINCT subject_id) AS n_patients,
  COUNT(*) FILTER (WHERE status <> 'no_record') AS n_drawn_by_charttime,
  COUNT(*) FILTER (WHERE status = 'drawn_not_reported') AS n_not_stored_by_landmark,
  COUNT(DISTINCT hadm_id) FILTER (WHERE status = 'drawn_not_reported') AS n_admissions_with_pending_result
FROM sensitivity_review
GROUP BY landmark_hours
ORDER BY landmark_hours;

CREATE OR REPLACE TABLE summary_landmark_by_lab AS
SELECT
  landmark_hours,
  lab_name,
  COUNT(*) FILTER (WHERE status <> 'no_record') AS n_drawn_by_charttime,
  COUNT(*) FILTER (WHERE status = 'drawn_not_reported') AS n_not_stored_by_landmark
FROM sensitivity_review
GROUP BY landmark_hours, lab_name
ORDER BY landmark_hours, lab_name;
