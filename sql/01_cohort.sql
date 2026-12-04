-- Adult admissions still in the hospital and alive 48 hours after admission.
-- Follow-up then runs to in-hospital death, discharge, or day 30 from admission.
-- Discharge and day 30 are censoring. In-hospital death inside that window is the event.
--
-- Day 30 is 30 days after admission, so the follow-up after the landmark is 28 days.
-- An admission with anchor_age under 18, a missing age, death already recorded at
-- the landmark, or discharge at or before the landmark is kept on cohort_screen
-- and left out of cohort.

CREATE OR REPLACE TABLE cohort_screen AS
WITH stays AS (
  SELECT
    a.subject_id,
    a.hadm_id,
    p.gender,
    p.anchor_age,
    a.admittime,
    a.dischtime,
    a.deathtime,
    a.hospital_expire_flag,
    a.admittime + INTERVAL 48 HOUR AS landmark_time,
    a.admittime + INTERVAL 30 DAY AS day30_time
  FROM admissions AS a
  INNER JOIN patients AS p
    ON a.subject_id = p.subject_id
),
classified AS (
  SELECT
    stays.*,
    CASE
      WHEN anchor_age IS NULL OR anchor_age < 18 THEN 'under_18'
      WHEN deathtime IS NOT NULL AND deathtime <= landmark_time THEN 'died_by_landmark'
      WHEN dischtime IS NULL OR dischtime <= landmark_time THEN 'left_by_landmark'
      ELSE 'included'
    END AS screen_status,
    -- In this demo deathtime is never earlier than dischtime, and sometimes it
    -- falls about a day later even though hospital_expire_flag is 1. Those
    -- patients died during the stay. The event time is dischtime in that case,
    -- because that is when the hospitalization ended.
    CASE
      WHEN hospital_expire_flag = 1
       AND deathtime IS NOT NULL
       AND deathtime > dischtime
        THEN dischtime
      WHEN hospital_expire_flag = 1
       AND deathtime IS NOT NULL
        THEN deathtime
      ELSE NULL
    END AS death_event_time
  FROM stays
)
SELECT
  subject_id,
  hadm_id,
  gender,
  anchor_age,
  admittime,
  dischtime,
  deathtime,
  hospital_expire_flag,
  landmark_time,
  day30_time,
  screen_status,
  death_event_time,
  CASE
    WHEN screen_status = 'included'
     AND death_event_time IS NOT NULL
     AND death_event_time <= day30_time
      THEN 1
    ELSE 0
  END AS death_by_day30,
  CASE
    WHEN screen_status <> 'included' THEN NULL
    WHEN death_event_time IS NOT NULL AND death_event_time <= day30_time THEN death_event_time
    WHEN dischtime <= day30_time THEN dischtime
    ELSE day30_time
  END AS followup_end
FROM classified;

CREATE OR REPLACE TABLE cohort AS
SELECT
  subject_id,
  hadm_id,
  gender,
  anchor_age,
  admittime,
  dischtime,
  deathtime,
  hospital_expire_flag,
  landmark_time,
  day30_time,
  death_event_time,
  death_by_day30,
  followup_end,
  date_diff('minute', landmark_time, followup_end) AS followup_minutes,
  date_diff('minute', landmark_time, followup_end) / 60.0 AS followup_hours,
  CASE
    WHEN death_by_day30 = 1 THEN 'death'
    WHEN dischtime <= day30_time THEN 'censored_discharge'
    ELSE 'censored_day30'
  END AS outcome
FROM cohort_screen
WHERE screen_status = 'included';
