# Interview notes

These are the notes I would use to walk someone through the SQL. The numbers are from the MIMIC-IV demo run. The fixture tests are the cases I can explain without the file open.

## Cohort, `sql/01_cohort.sql`

Admissions are joined to patients with an inner join on `subject_id`. The landmark is `admittime` plus 48 hours, and day 30 is `admittime` plus 30 days. A stay is included when `anchor_age` is 18 or older, `dischtime` is after the landmark, and `deathtime` is null or after the landmark. Everyone else stays on `cohort_screen` with the first failing reason: `under_18`, `died_by_landmark`, or `left_by_landmark`.

On the demo that keeps 220 admissions from 99 of the 100 patients. Two stays had a death by 48 hours, and 53 had already ended. Forty-one of the 99 patients have more than one included stay, so the row is the admission.

Follow-up ends at the first of in-hospital death, discharge, or day 30. Discharge and day 30 are censoring. The death time is a second case expression. In this file `deathtime` is never earlier than `dischtime`, and sometimes it falls about a day later even though `hospital_expire_flag` is 1. For those stays the event time is `dischtime`, because that is when the hospitalization ended. Three of the 12 deaths by day 30 have that pattern.

The boundaries are part of the test. Age 18 stays in and age 17 stays out. A discharge exactly at the landmark is out. A death at 12 hours is out even though the discharge is at the same time, because the death check comes first.

## First and last labs, `sql/02_lab_windows.sql`

The cohort is inner joined to `labevents` on `hadm_id`, and `labevents` is inner joined to `lab_map` on `itemid`. The map is five blood items: creatinine 50912, hemoglobin 51222, platelets 51265, sodium 50983, lactate 50813. A row with a null `hadm_id` never joins. A urine creatinine with a different itemid never joins. `charttime` has to be at or before the landmark, so a draw in the hour after the landmark is ignored, and a draw at the landmark instant is kept. Draws before `admittime` stay in when they carry the admission id.

`row_number` is the window. One numbering is `ORDER BY charttime, labevent_id` and keeps `rn_asc = 1`, the first draw. The other is `ORDER BY charttime DESC, labevent_id DESC` and keeps the last draw. `labevent_id` is the tie break so two results at the same minute have a stable order. The partition is `hadm_id, lab_name`.

Same-day conflicts are not a window. `count(distinct valuenum)` is a grouped query on `hadm_id, lab_name, chart_date`, joined back. A text result with a null `valuenum` does not add a distinct value. I did it as a join because a distinct count inside the window is the part I would not want to depend on.

## The review row, `sql/03_review_rows.sql`

Included admissions are cross joined to the five lab names and to the two window names, `first` and `last`. That roster is left joined to `lab_windows`. The left join is the point. An inner join would drop the missing lactate, and the denominator would only contain people who had the lab.

The status case is ordered. No joined row is `no_record`. A null `storetime`, or a `storetime` after the landmark, is `drawn_not_reported`. A result stored by the landmark with more than one numeric value that chart date is `conflicting_same_day`. Anything else stored by the landmark is `available`. A `storetime` equal to the landmark is available, because the comparison is `storetime > landmark`. Timing comes before the conflict check, so a day with two values is still "not stored yet" when the result has not been entered.

On the demo last draw, 152 of 1,100 admission-lab rows have no draw, 735 are stored with one value, 166 are stored with more than one value that day, and 47 were drawn and not stored yet. The 47 sit on 16 admissions. The first draw moves only 1 of 948. I quote the last draw, because first and last are two rows for one lab and a model looking backward would take the latest.

## Counts, `sql/04_summary.sql`

The counts are conditional aggregates, `count(*) filter (where ...)`, grouped by window. `summary_report_lag` is only the last-draw rows that were stored after the landmark. It uses `grouping sets` so there is a row per lab and a row for all of them. The median there is how late those 47 results were, which on the demo is a median of 29 minutes. A null `storetime` stays in the pending count and stays out of the lag, because there is no duration. The fixture has one of those, a platelet result that was never stored.

## 24, 48, and 72 hours, `sql/05_landmark_sensitivity.sql`

The hour grid is a three-row values list, cross joined to admissions. Each stay gets its own landmark time, `admittime` plus 24, 48, or 72 hours. The inclusion rule is the same as the main cohort, so the 48 hour row has to match the last-window count. The runner checks that. On the demo it is 47 of 948, with 220 stays.

The last-draw window is partitioned by `landmark_hours, hadm_id, lab_name`, ordered by `charttime desc, labevent_id desc`. The same-day count is grouped inside that hour as well. A value drawn later on the same calendar day is invisible at 48 hours and visible at 72. In the fixture, sodium at the landmark looks like one value at 48 hours and like two values at 72 hours.

The cohort is not held fixed. At 24 hours, 245 stays from all 100 patients are still open, and 55 of 960 drawn labs are not stored. At 72 hours, 188 stays from 89 patients remain, and 33 of 832 drawn labs are not stored. Lactate is 0 pending at all three hours (0 of 87, 0 of 98, 0 of 98). The drop from 55 to 33 is not "the same labs got stored." Stays leave the cohort, and new draws enter. The fixture lactate shows the other direction in one person: no draw by 24 hours, drawn and not stored at 48, stored by 72.

## Reporting delay, `sql/06_reporting_delay.sql`

This one is not a landmark. `labevents` is inner joined to `lab_map`, limited to rows with an admission id and both timestamps. The delay is `date_diff('minute', charttime, storetime) / 60.0`.

The quantiles are windows: `quantile_cont(delay_hours, 0.25)`, `median`, and `quantile_cont(delay_hours, 0.75)`, each `over (partition by lab_name)`. An unpartitioned window over the whole set makes the "all" row. The IQR is the 75th percentile minus the 25th, computed before rounding. `count(*) filter (where delay_hours < 0)` is in the same window, and on this file it is 0 for every lab.

There are 9,834 results. The median wait is 1.08 hours, and the middle half runs from 0.7 to 1.55 hours (IQR 0.85). Creatinine and sodium are 1.33 hours. Hemoglobin is 0.83 and platelets 0.85. Lactate is 0.05 hours, about 3 minutes, with the middle half between 0.03 and 0.07. That is the reason the lactate pending count stays at zero. The fixture checks the interpolation on purpose: five creatinine gaps of 2 hours and one gap of 24 hours still have quartiles at 2 hours, and two lactate gaps of 1 and 12 hours have quartiles at 3.75, 6.5, and 9.25.

## What I would not claim

This is a 100-patient public demo. The counts are a check on how a landmark cohort treats lab time. They are not a validation of a model, and they are not a study of how labs should be used in care.
