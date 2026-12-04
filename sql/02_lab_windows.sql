-- First and last draw of five labs at or before the 48 hour landmark.
-- charttime orders the draws. labevent_id breaks ties.
-- A row with no charttime, a row after the landmark, or a row with no hadm_id
-- is not a candidate. Same-day conflict counts distinct numeric values on the
-- chart date among those candidates. A text-only result does not add a value.

CREATE OR REPLACE TABLE lab_map AS
SELECT
  itemid,
  CASE itemid
    WHEN 50912 THEN 'creatinine'
    WHEN 51222 THEN 'hemoglobin'
    WHEN 51265 THEN 'platelets'
    WHEN 50983 THEN 'sodium'
    WHEN 50813 THEN 'lactate'
  END AS lab_name,
  label,
  fluid,
  category
FROM d_labitems
WHERE itemid IN (50912, 51222, 51265, 50983, 50813);

CREATE OR REPLACE TABLE lab_windows AS
WITH scoped AS (
  SELECT
    c.subject_id,
    c.hadm_id,
    c.landmark_time,
    m.lab_name,
    le.labevent_id,
    le.itemid,
    le.charttime,
    le.storetime,
    le.valuenum,
    le.valueuom,
    CAST(le.charttime AS DATE) AS chart_date
  FROM cohort AS c
  INNER JOIN labevents AS le
    ON le.hadm_id = c.hadm_id
  INNER JOIN lab_map AS m
    ON m.itemid = le.itemid
  WHERE le.charttime IS NOT NULL
    AND le.charttime <= c.landmark_time
),
day_values AS (
  SELECT
    hadm_id,
    lab_name,
    chart_date,
    COUNT(DISTINCT valuenum) AS same_day_n_values
  FROM scoped
  GROUP BY hadm_id, lab_name, chart_date
),
ranked AS (
  SELECT
    s.subject_id,
    s.hadm_id,
    s.landmark_time,
    s.lab_name,
    s.labevent_id,
    s.itemid,
    s.charttime,
    s.storetime,
    s.valuenum,
    s.valueuom,
    s.chart_date,
    d.same_day_n_values,
    ROW_NUMBER() OVER (
      PARTITION BY s.hadm_id, s.lab_name
      ORDER BY s.charttime, s.labevent_id
    ) AS rn_asc,
    ROW_NUMBER() OVER (
      PARTITION BY s.hadm_id, s.lab_name
      ORDER BY s.charttime DESC, s.labevent_id DESC
    ) AS rn_desc
  FROM scoped AS s
  INNER JOIN day_values AS d
    ON d.hadm_id = s.hadm_id
   AND d.lab_name = s.lab_name
   AND d.chart_date = s.chart_date
)
SELECT
  subject_id,
  hadm_id,
  landmark_time,
  lab_name,
  labevent_id,
  itemid,
  charttime,
  storetime,
  valuenum,
  valueuom,
  chart_date,
  same_day_n_values,
  'first' AS window_name
FROM ranked
WHERE rn_asc = 1
UNION ALL
SELECT
  subject_id,
  hadm_id,
  landmark_time,
  lab_name,
  labevent_id,
  itemid,
  charttime,
  storetime,
  valuenum,
  valueuom,
  chart_date,
  same_day_n_values,
  'last' AS window_name
FROM ranked
WHERE rn_desc = 1;
