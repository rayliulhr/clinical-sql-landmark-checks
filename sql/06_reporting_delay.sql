-- Hours from charttime to storetime for the five blood items.
-- Every admission-linked row with both timestamps is included, whether or not
-- the admission is in the 48 hour cohort. A null storetime has no duration and
-- is left out. Quantiles use a window so each lab is one partition.
-- IQR is the 75th percentile minus the 25th.

CREATE OR REPLACE TABLE summary_reporting_delay AS
WITH delays AS (
  SELECT
    m.lab_name,
    date_diff('minute', le.charttime, le.storetime) / 60.0 AS delay_hours
  FROM labevents AS le
  INNER JOIN lab_map AS m
    ON m.itemid = le.itemid
  WHERE le.hadm_id IS NOT NULL
    AND le.charttime IS NOT NULL
    AND le.storetime IS NOT NULL
),
by_lab AS (
  SELECT DISTINCT
    lab_name,
    COUNT(*) OVER (PARTITION BY lab_name) AS n_results,
    COUNT(*) FILTER (WHERE delay_hours < 0) OVER (PARTITION BY lab_name) AS n_stored_before_draw,
    quantile_cont(delay_hours, 0.25) OVER (PARTITION BY lab_name) AS q25_hours,
    median(delay_hours) OVER (PARTITION BY lab_name) AS median_hours,
    quantile_cont(delay_hours, 0.75) OVER (PARTITION BY lab_name) AS q75_hours
  FROM delays
),
overall AS (
  SELECT DISTINCT
    'all' AS lab_name,
    COUNT(*) OVER () AS n_results,
    COUNT(*) FILTER (WHERE delay_hours < 0) OVER () AS n_stored_before_draw,
    quantile_cont(delay_hours, 0.25) OVER () AS q25_hours,
    median(delay_hours) OVER () AS median_hours,
    quantile_cont(delay_hours, 0.75) OVER () AS q75_hours
  FROM delays
),
combined AS (
  SELECT * FROM overall
  UNION ALL
  SELECT * FROM by_lab
)
SELECT
  lab_name,
  n_results,
  n_stored_before_draw,
  ROUND(q25_hours, 2) AS q25_hours,
  ROUND(median_hours, 2) AS median_hours,
  ROUND(q75_hours, 2) AS q75_hours,
  ROUND(q75_hours - q25_hours, 2) AS iqr_hours
FROM combined
ORDER BY CASE WHEN lab_name = 'all' THEN 0 ELSE 1 END, lab_name;
