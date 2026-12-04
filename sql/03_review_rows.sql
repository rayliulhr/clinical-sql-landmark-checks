-- One row for every included admission, lab, and window, including labs
-- that were never drawn. The roster is a cross join. The draws are left joined,
-- so a miss stays in the table as no_record.
--
-- Status, in this order:
--   no_record              nothing drawn at or before the landmark
--   drawn_not_reported     drawn, and storetime is null or after the landmark
--   conflicting_same_day   stored by the landmark, and that chart date has
--                          more than one distinct numeric value
--   available              stored by the landmark, with a single numeric value that day
--
-- A draw at the landmark instant counts. A result stored at that same instant
-- is available. Timing is applied before the same-day check, so a result that
-- is not stored yet is drawn_not_reported even if the day also has two values.

CREATE OR REPLACE TABLE review_rows AS
WITH roster AS (
  SELECT
    c.subject_id,
    c.hadm_id,
    c.landmark_time,
    labs.lab_name,
    windows.window_name
  FROM cohort AS c
  CROSS JOIN (SELECT DISTINCT lab_name FROM lab_map) AS labs
  CROSS JOIN (VALUES ('first'), ('last')) AS windows(window_name)
)
SELECT
  r.subject_id,
  r.hadm_id,
  r.landmark_time,
  r.lab_name,
  r.window_name,
  lw.labevent_id,
  lw.itemid,
  lw.charttime,
  lw.storetime,
  lw.valuenum,
  lw.valueuom,
  lw.chart_date,
  lw.same_day_n_values,
  CASE
    WHEN lw.labevent_id IS NULL THEN 'no_record'
    WHEN lw.storetime IS NULL OR lw.storetime > r.landmark_time THEN 'drawn_not_reported'
    WHEN lw.same_day_n_values > 1 THEN 'conflicting_same_day'
    ELSE 'available'
  END AS status
FROM roster AS r
LEFT JOIN lab_windows AS lw
  ON lw.hadm_id = r.hadm_id
 AND lw.lab_name = r.lab_name
 AND lw.window_name = r.window_name;
