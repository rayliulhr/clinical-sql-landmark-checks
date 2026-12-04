# Is the lab result really available at the landmark?

Was the lab result on the chart 48 hours after admission, or had the sample only been drawn?

I wrote this to practice that check in SQL. The data are the MIMIC-IV Clinical Database Demo v2.2, the public 100-patient subset on PhysioNet. The code uses DuckDB. A landmark model freezes each hospital stay at a set time and is only allowed to see what was already known. In MIMIC-IV, `charttime` is when the sample was drawn and `storetime` is when the result was entered. The draw time treats the result as known once the blood is in the tube. The result time treats it as known once it has been entered. For a chart review at the landmark, the result time is what the chart would have shown.

## What the demo shows

The demo file has 100 patients and 275 hospital admissions. The cohort keeps an admission when `anchor_age` is at least 18, the person is still in the hospital 48 hours after admission, and death has not already been recorded by then. Nobody in this file is under 18. Two admissions had a death at or before 48 hours, and 53 had already ended, so 220 admissions from 99 patients remain. Forty-one of those patients have more than one included stay. The row is the admission, and the landmark is 48 hours after that admission.

Follow-up then runs from the landmark to the first of three times: in-hospital death, hospital discharge, or 30 days after admission. Discharge and day 30 are censoring. Death during the stay, on or before day 30, is the event. By day 30 there were 12 in-hospital deaths, 204 discharges, and 4 stays that were still open. For three of the deaths the death timestamp falls about a day after the discharge timestamp. Those three still count as in-hospital deaths, and their follow-up ends at discharge, which is when the hospitalization ended. `results/km_overall.csv` is the Kaplan-Meier curve for that follow-up, so the outcome table can be checked on this demo.

The labs are creatinine (itemid 50912), hemoglobin (51222), platelets (51265), sodium (50983), and lactate (50813). Each lab is one item, so chemistry sodium stays separate from the blood-gas sodium. For every included admission and each lab, the SQL keeps the earliest draw and the latest draw with `charttime` at or before the landmark. Every admission still gets a row when the lab is missing. A draw that carries the admission id is included when it falls before `admittime` as well.

On the latest draw, 948 of the 1,100 admission-lab pairs had a sample drawn by the landmark. Of those 948, 47 were not stored until after the landmark. Those 47 sit on 16 admissions, so several labs from the same stay often move together. The stored-late results landed between 1 minute and 7 hours 28 minutes after the landmark, with a median of 29 minutes. Creatinine and sodium each account for 15 of the 47, with a median of 21 minutes. Hemoglobin accounts for 8 (median 44 minutes) and platelets for 9 (median 31 minutes). Twenty-four of the 47 also had two different numbers on the same calendar day. They stay in the 47, because the result was not in yet.

The earliest draw almost never moves. One of the same 948 was still unstored: a creatinine whose `charttime` is the landmark itself, stored 87 minutes later (`results/summary_first_pending.csv`). A short reporting delay looks like this. A lab drawn early in the stay is back by 48 hours, and a lab drawn near the landmark sometimes is not.

The other latest-draw rows were 735 with a result stored and a single number that day, 166 with a result stored and more than one number on that calendar day, and 152 with no draw by the landmark. A conflicting row means that calendar day has more than one numeric result, so the day does not have a single value. Repeat labs do that. Lactate has 41 such rows here. Lactate contributed none of the 47. In this file it is the blood-gas item, and whenever a sample had been drawn by the landmark the result was already stored.

| Lab | Stored, one value | Drawn, not stored yet | Stored, more than one value that day | No draw |
| --- | ---: | ---: | ---: | ---: |
| Creatinine | 170 | 15 | 28 | 7 |
| Hemoglobin | 170 | 8 | 34 | 8 |
| Platelets | 172 | 9 | 31 | 8 |
| Sodium | 166 | 15 | 32 | 7 |
| Lactate | 57 | 0 | 41 | 122 |

## The same check at 24 and 72 hours

Forty-eight hours is one choice of landmark. I ran the same last-draw rule at 24, 48, and 72 hours. The cohort changes with the clock, because the stay has to be open and the patient alive at that hour. That leaves 245 admissions from all 100 patients at 24 hours, the 220 admissions from 99 patients at 48 hours, and 188 admissions from 89 patients at 72 hours.

Of the labs drawn by that hour, the ones not yet stored are 55 of 960 at 24 hours, 47 of 948 at 48 hours, and 33 of 832 at 72 hours. The 48 hour pair is the main count above. The share shrinks a little as the landmark moves later, and it is still there at 72 hours. Lactate is 0 of 87, 0 of 98, and 0 of 98 at those three hours. Creatinine, hemoglobin, platelets, and sodium account for every pending row.

![Percent of last draws not stored yet at 24, 48, and 72 hours](results/landmark_sensitivity.png)

A result that is still out at 48 hours can be in the chart by 72, and a sample drawn between those hours can be new and still pending. The three bars are different sets of stays and labs.

## How long a result takes to be entered

`results/summary_reporting_delay.csv` is the wait from `charttime` to `storetime` for every admission-linked row of these five items, whether or not the stay is in the 48 hour cohort. There are 9,834 results, and none were stored before the draw. The median wait is 1.08 hours. The middle half, the 25th percentile to the 75th, runs from 0.7 to 1.55 hours, so the interquartile range is 0.85 hours.

Creatinine and sodium share a median of 1.33 hours (IQR 0.77, from 1.03 to 1.8). Hemoglobin is 0.83 hours (IQR 0.73) and platelets 0.85 (IQR 0.75). Lactate is 0.05 hours, about 3 minutes, and its middle half sits between 0.03 and 0.07 hours. In this file every lactate drawn by 24, 48, or 72 hours was already stored. These quartiles describe the reporting time of the item. They are not limited to the rows that happen to cross a landmark.

A line I would put on a CV: Wrote SQL (DuckDB) cohort and lab-availability checks on the public MIMIC-IV demo, with tests on a fictional fixture; reporting time moved 47 of 948 labs out of the 48-hour landmark window.

These counts describe one public 100-patient demo. They do not validate a model, and they are not a real-world evidence study.

## How to run

Python 3.11 or newer, then:

```bash
pip install -r requirements.txt
python run.py
python -m pytest
```

`python run.py` downloads four hosp files from PhysioNet (about 2 MB compressed), checks the SHA-256 sums published with demo version 2.2, loads them into `data/mimic_iv_demo.duckdb`, runs the SQL in `sql/`, and writes counts to `results/`. Raw files and the database stay in `data/` and are not in git. Patient-level outputs are written locally and gitignored. The aggregate CSVs are committed so the numbers above can be checked without a download. `python -m pytest` runs the same SQL on a made-up fixture of seven admissions and does not download anything. `make test` and `make run` call the same commands. GitHub Actions runs the fixture tests only.

## What is in the repository

`download_data.py` fetches the files. `run.py` is the pipeline. `sql/01_cohort.sql` builds the cohort. `sql/02_lab_windows.sql` uses `row_number` to keep the first and last draw at or before the landmark. `sql/03_review_rows.sql` cross joins every included admission to the five labs and both windows, then left joins the draws, so a missing lab remains a row. `sql/04_summary.sql` counts how many charttime-available labs change when `storetime` is used. `sql/05_landmark_sensitivity.sql` repeats the last-draw check at 24, 48, and 72 hours. `sql/06_reporting_delay.sql` takes the median and interquartile range of the draw-to-entry wait for each lab. `analysis/cohort_check.py` turns the follow-up times into the Kaplan-Meier file, and `analysis/plot_sensitivity.py` writes the bar chart. `schema/` has the column list and a short data dictionary. `docs/interview-notes.md` walks through the joins, the window functions, and the cases the tests are meant to catch. `tests/fixtures/` holds the made-up admissions, and `tests/test_fixture.py` has the expected status of each row, written out by hand.

The fixture has seven admissions. Four stay in the cohort: one with stored labs and two creatinine values on the later day, one in-hospital death whose death timestamp is after discharge, one stay that is still open at day 30, and one 18-year-old with a platelet result that was never stored and a creatinine stored after the landmark. Three stay out: a 17-year-old, a death at 12 hours, and a discharge at 24 hours. A urine creatinine, a lab with no admission id, and labs drawn after the landmark are in the file and are not selected.

## Data and license

The code in this repository is under the MIT license (see `LICENSE`). That license covers the code, and the MIMIC-IV demo stays under its own license.

The demo is MIMIC-IV Clinical Database Demo version 2.2, from <https://physionet.org/content/mimic-iv-demo/2.2/>. It is open access. The database is made available under the [Open Database License](http://opendatacommons.org/licenses/odbl/1.0/). Any rights in individual contents of the database are licensed under the [Database Contents License](http://opendatacommons.org/licenses/dbcl/1.0/). This repository does not redistribute the source CSVs. The aggregate counts in `results/` were computed from that demo.

Cite the demo, the MIMIC-IV paper, and PhysioNet when you use the data.

Johnson, A., Bulgarelli, L., Pollard, T., Horng, S., Celi, L. A., and Mark, R. (2023). MIMIC-IV Clinical Database Demo (version 2.2). PhysioNet. <https://doi.org/10.13026/dp1f-ex47>

Johnson, A. E. W., Bulgarelli, L., Shen, L., Gayles, A., Shammout, A., Horng, S., Pollard, T. J., Hao, S., Moody, B., Gow, B., Lehman, L. H., Celi, L. A., and Mark, R. G. (2023). MIMIC-IV, a freely accessible electronic health record dataset. Scientific Data, 10, 1. <https://doi.org/10.1038/s41597-022-01899-x>

Goldberger, A. L., Amaral, L. A. N., Glass, L., Hausdorff, J. M., Ivanov, P. Ch., Mark, R. G., Mietus, J. E., Moody, G. B., Peng, C.-K., and Stanley, H. E. (2000). PhysioBank, PhysioToolkit, and PhysioNet: Components of a new research resource for complex physiologic signals. Circulation, 101(23), e215–e220. <https://doi.org/10.1161/01.CIR.101.23.e215>

The full MIMIC-IV database needs credentialed access and a data use agreement. This project uses the demo only.

## A note on tooling

An AI coding assistant drafted the SQL, the tests, and this write-up from a short design note. The fixture expectations are written out row by row in `tests/test_fixture.py`, so the queries can be checked without the MIMIC files. The counts above come from `python run.py` on demo version 2.2.
