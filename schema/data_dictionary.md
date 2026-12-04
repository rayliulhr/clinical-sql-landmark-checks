# Data dictionary

The source tables are the hosp module of MIMIC-IV Clinical Database Demo v2.2. `schema/schema.sql` lists the columns. This note covers the columns the SQL uses, the five lab items, and the tables the scripts create.

## patients

`subject_id` is the patient. `gender` is carried onto the cohort and is not used in the inclusion rule. `anchor_age` is the age at the shifted anchor year. The cohort keeps ages of 18 and older. A missing age is screened out with the under-18 rows. In this demo file every age is between 21 and 91, so the age rule drops nobody here. It is still in the SQL, and the fixture has a 17-year-old and an 18-year-old. `dod` is a date of death that can fall after the hospital stay. The landmark uses `admissions.deathtime` instead, because that is the in-hospital death time.

## admissions

`hadm_id` is the hospital admission. A patient with several stays can contribute several rows. `admittime` starts the clock. The landmark is 48 hours later, and day 30 is 30 days later. `dischtime` is the end of the stay. `deathtime` is the in-hospital death time, and it is null when `hospital_expire_flag` is 0. In this demo file the flag and `deathtime` agree on all 15 in-hospital deaths. `deathtime` is never earlier than `dischtime`. On four admissions it falls about a day after `dischtime` even though the flag says the patient died in the hospital. For those stays the follow-up event time is `dischtime`.

An admission is included when the age rule passes, `dischtime` is after the landmark, and death has not already been recorded at the landmark (`deathtime` is null or after the landmark). `cohort_screen.screen_status` records the first reason otherwise: `under_18`, `died_by_landmark`, or `left_by_landmark`.

Among included admissions, `outcome` is `death`, `censored_discharge`, or `censored_day30`. Death means the in-hospital death time, after the adjustment above, falls after the landmark and on or before day 30. A discharge on or before day 30 censors at `dischtime`. A stay that is still open at day 30 censors at day 30. `followup_minutes` is the length of that interval.

## labevents and d_labitems

`charttime` is when the sample was drawn. `storetime` is when the result was entered. `valuenum` is the numeric result and `valueuom` is the unit. `hadm_id` links a lab to a stay. Rows with a null `hadm_id` are not used. A draw counts when `charttime` is at or before the landmark. That includes draws before `admittime` when they still carry the admission id, which is how labs from the emergency department are stored on the stay.

`d_labitems` maps `itemid` to a label, fluid, and category. This demo build of the table has 1,622 rows and no LOINC column.

The SQL keeps one blood item per lab:

| lab | itemid | label in d_labitems | fluid | category | unit on the demo rows |
| --- | --- | --- | --- | --- | --- |
| creatinine | 50912 | Creatinine | Blood | Chemistry | mg/dL |
| hemoglobin | 51222 | Hemoglobin | Blood | Hematology | g/dL |
| platelets | 51265 | Platelet Count | Blood | Hematology | K/uL |
| sodium | 50983 | Sodium | Blood | Chemistry | mEq/L |
| lactate | 50813 | Lactate | Blood | Blood Gas | mmol/L |

Other dictionary rows share parts of these names. In the demo `labevents` file, the similar items that actually have rows, and that this project leaves out, are blood-gas hemoglobin (`50811`, 127 rows with an admission id), whole-blood sodium (`50824`, 122), and whole-blood creatinine (`52024`, 5 rows and no admission id). One item per lab means a same-day conflict is two results of that item, not two methods.

## Derived tables

`lab_windows` has the earliest and latest candidate draw for each included admission and lab. `window_name` is `first` or `last`. Order is `charttime`, then `labevent_id`. `same_day_n_values` is the number of distinct numeric results on that chart date among draws at or before the landmark. A null `valuenum` does not add a distinct value.

`review_rows` has one row for every included admission, every lab, and both windows. The labs are left joined, so a lab that was never drawn stays in the table. `status` is one of:

- `available`: `storetime` is at or before the landmark, and the chart date has a single numeric value.
- `drawn_not_reported`: the sample was drawn by the landmark, and `storetime` is null or after the landmark.
- `conflicting_same_day`: the result was stored by the landmark, and the chart date has more than one numeric value.
- `no_record`: nothing was drawn at or before the landmark.

Timing is applied first. A result that is not stored yet is `drawn_not_reported` even when that calendar day also has two numbers. `summary_timing_shift` counts those rows, separately for the first draw and the last draw. The last draw is the value a model would take if it looked backward from the landmark. `summary_report_lag` is the delay, in minutes after the landmark, for last draws that have a `storetime` after the landmark. A null `storetime` stays in the pending count and is left out of the lag, because there is no duration. `summary_first_pending` lists the first-draw rows that were still unstored.

`summary_landmark_sensitivity` repeats the last-draw count at 24, 48, and 72 hours. Each hour has its own cohort, because the stay has to be open at that hour. `summary_landmark_by_lab` splits the same count by lab. `summary_reporting_delay` is the hours from `charttime` to `storetime` for every admission-linked row of the five items that has both timestamps. The median, the 25th percentile, and the 75th percentile are window quantiles within each lab. The interquartile range is the 75th minus the 25th. A null `storetime` is left out of that table.
