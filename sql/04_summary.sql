-- Counts for the cohort and for the charttime versus storetime comparison.
-- The last window is the draw a backward-looking model would use. The first
-- window is the earliest draw at or before the landmark. Both denominators
-- are admission-lab pairs with a charttime at or before the landmark.

CREATE OR REPLACE TABLE summary_cohort AS
SELECT
  (SELECT COUNT(*) FROM patients) AS n_patients_in_source,
  (SELECT COUNT(*) FROM admissions) AS n_admissions_in_source,
  (SELECT COUNT(*) FROM cohort_screen WHERE screen_status = 'under_18') AS n_under_18,
  (SELECT COUNT(*) FROM cohort_screen WHERE screen_status = 'died_by_landmark') AS n_died_by_landmark,
  (SELECT COUNT(*) FROM cohort_screen WHERE screen_status = 'left_by_landmark') AS n_left_by_landmark,
  (SELECT COUNT(*) FROM cohort) AS n_included,
  (SELECT COUNT(DISTINCT subject_id) FROM cohort) AS n_patients,
  (
    SELECT COUNT(*)
    FROM (
      SELECT subject_id
      FROM cohort
      GROUP BY subject_id
      HAVING COUNT(*) > 1
    ) AS multi
  ) AS n_patients_with_more_than_one_included_admission,
  (SELECT CAST(SUM(death_by_day30) AS BIGINT) FROM cohort) AS n_death_by_day30,
  (SELECT COUNT(*) FROM cohort WHERE outcome = 'censored_discharge') AS n_censored_discharge,
  (SELECT COUNT(*) FROM cohort WHERE outcome = 'censored_day30') AS n_censored_day30,
  (
    SELECT COUNT(*)
    FROM cohort
    WHERE death_by_day30 = 1
      AND deathtime > dischtime
  ) AS n_death_timestamp_after_discharge;

CREATE OR REPLACE TABLE summary_timing_shift AS
SELECT
  window_name,
  COUNT(*) AS n_admission_lab_rows,
  COUNT(*) FILTER (WHERE status <> 'no_record') AS n_drawn_by_charttime,
  COUNT(*) FILTER (WHERE status = 'drawn_not_reported') AS n_not_stored_by_landmark,
  COUNT(*) FILTER (WHERE status = 'available') AS n_available,
  COUNT(*) FILTER (WHERE status = 'conflicting_same_day') AS n_conflicting_same_day,
  COUNT(*) FILTER (WHERE status = 'no_record') AS n_no_record,
  COUNT(*) FILTER (
    WHERE status = 'drawn_not_reported' AND same_day_n_values > 1
  ) AS n_not_stored_and_same_day_conflict,
  COUNT(DISTINCT hadm_id) FILTER (WHERE status = 'drawn_not_reported') AS n_admissions_with_pending_result
FROM review_rows
GROUP BY window_name
ORDER BY window_name;

CREATE OR REPLACE TABLE summary_by_status AS
SELECT
  window_name,
  lab_name,
  status,
  COUNT(*) AS n
FROM review_rows
GROUP BY window_name, lab_name, status
ORDER BY
  window_name,
  lab_name,
  CASE status
    WHEN 'available' THEN 1
    WHEN 'drawn_not_reported' THEN 2
    WHEN 'conflicting_same_day' THEN 3
    ELSE 4
  END;

-- The first-window rows that were still unstored. On the demo this is a single
-- creatinine drawn at the landmark. minutes_stored_after_landmark is null when
-- storetime itself is null.
CREATE OR REPLACE TABLE summary_first_pending AS
SELECT
  lab_name,
  date_diff('minute', charttime, landmark_time) AS minutes_drawn_before_landmark,
  date_diff('minute', landmark_time, storetime) AS minutes_stored_after_landmark
FROM review_rows
WHERE window_name = 'first'
  AND status = 'drawn_not_reported'
ORDER BY lab_name, minutes_drawn_before_landmark;

-- How long after the landmark the pending results were stored.
-- A null storetime is a pending result in summary_timing_shift and is absent
-- here, because there is no duration to measure.
CREATE OR REPLACE TABLE summary_report_lag AS
SELECT
  CASE WHEN lab_name IS NULL THEN 'all' ELSE lab_name END AS lab_name,
  n_results,
  min_minutes_after_landmark,
  median_minutes_after_landmark,
  max_minutes_after_landmark
FROM (
  SELECT
    lab_name,
    COUNT(*) AS n_results,
    MIN(mins) AS min_minutes_after_landmark,
    ROUND(MEDIAN(mins), 1) AS median_minutes_after_landmark,
    MAX(mins) AS max_minutes_after_landmark
  FROM (
    SELECT
      lab_name,
      date_diff('minute', landmark_time, storetime) AS mins
    FROM review_rows
    WHERE window_name = 'last'
      AND status = 'drawn_not_reported'
      AND storetime IS NOT NULL
  ) AS pending
  GROUP BY GROUPING SETS ((lab_name), ())
) AS grouped
ORDER BY CASE WHEN lab_name IS NULL THEN 0 ELSE 1 END, lab_name;
