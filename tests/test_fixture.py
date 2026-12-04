"""Hand-checked expectations for seven fictional admissions.

The SQL under test is the same files run.py uses. Nothing here is copied from
a previous query result. Each person is built so that one rule is visible:

101 stays 10 days and goes home alive. Creatinine has an early value of 1 and
two different values on the next day (2 and 4), so the first window is
available and the last window conflicts. Hemoglobin and platelets are single
stored results. Sodium is drawn and stored at the landmark instant. A later
sodium (151), a urine creatinine (80), and a hemoglobin with no hadm_id (13)
must not be chosen.

102 dies in hospital. Discharge is 2020-01-04 12:00 and the death timestamp is
two hours later. Follow-up ends at discharge. Lactate was drawn before the
landmark and stored six hours after it.

103 is still admitted on day 30, so follow-up is censored there. Two hemoglobin
results on 2020-01-01 (10 and 11.5) conflict. Sodium 138 was stored in time.

104 is 18, the youngest age that stays in. Platelets were drawn and never
stored. Creatinine was stored 10 hours after the landmark. A later creatinine
(9) is after the landmark and must be ignored.

105 is 17 and would otherwise qualify. 106 dies 12 hours after admission.
107 goes home at 24 hours and is alive. Their labs must not appear.
"""

from datetime import datetime
from pathlib import Path

import duckdb
import pytest

from analysis.cohort_check import kaplan_meier, write_kaplan_meier
from analysis.plot_sensitivity import write_sensitivity_figure
from pipeline import EXPECTED_LAB_MAP, run_sql

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
LABS = ("creatinine", "hemoglobin", "platelets", "sodium", "lactate")


def _read_csv(con, table, path, columns):
    column_map = ", ".join(f"'{name}': '{kind}'" for name, kind in columns.items())
    con.execute(
        f"""
        CREATE OR REPLACE TABLE {table} AS
        SELECT * FROM read_csv(
          ?,
          header = true,
          nullstr = '',
          columns = {{{column_map}}}
        )
        """,
        [str(path)],
    )


def load_fixture(con):
    _read_csv(
        con,
        "patients",
        FIXTURES / "patients.csv",
        {"subject_id": "BIGINT", "gender": "VARCHAR", "anchor_age": "INTEGER"},
    )
    _read_csv(
        con,
        "admissions",
        FIXTURES / "admissions.csv",
        {
            "subject_id": "BIGINT",
            "hadm_id": "BIGINT",
            "admittime": "TIMESTAMP",
            "dischtime": "TIMESTAMP",
            "deathtime": "TIMESTAMP",
            "hospital_expire_flag": "INTEGER",
        },
    )
    _read_csv(
        con,
        "d_labitems",
        FIXTURES / "d_labitems.csv",
        {
            "itemid": "BIGINT",
            "label": "VARCHAR",
            "fluid": "VARCHAR",
            "category": "VARCHAR",
        },
    )
    _read_csv(
        con,
        "labevents",
        FIXTURES / "labevents.csv",
        {
            "labevent_id": "BIGINT",
            "subject_id": "BIGINT",
            "hadm_id": "BIGINT",
            "itemid": "BIGINT",
            "charttime": "TIMESTAMP",
            "storetime": "TIMESTAMP",
            "valuenum": "DOUBLE",
            "valueuom": "VARCHAR",
        },
    )


@pytest.fixture(scope="module")
def db():
    con = duckdb.connect()
    load_fixture(con)
    run_sql(con, ROOT / "sql")
    return con


def expected_status():
    """Status of every included admission, lab, and window, assigned by hand."""
    status = {
        (hadm_id, lab, window): "no_record"
        for hadm_id in (1001, 1002, 1003, 1004)
        for lab in LABS
        for window in ("first", "last")
    }
    status[(1001, "creatinine", "first")] = "available"
    status[(1001, "creatinine", "last")] = "conflicting_same_day"
    for window in ("first", "last"):
        status[(1001, "hemoglobin", window)] = "available"
        status[(1001, "platelets", window)] = "available"
        status[(1001, "sodium", window)] = "available"
        status[(1002, "lactate", window)] = "drawn_not_reported"
        status[(1003, "hemoglobin", window)] = "conflicting_same_day"
        status[(1003, "sodium", window)] = "available"
        status[(1004, "platelets", window)] = "drawn_not_reported"
        status[(1004, "creatinine", window)] = "drawn_not_reported"
    return status


def test_screen_keeps_four_admissions(db):
    included = [row[0] for row in db.execute("SELECT hadm_id FROM cohort ORDER BY hadm_id").fetchall()]
    assert included == [1001, 1002, 1003, 1004]
    reasons = dict(db.execute("SELECT hadm_id, screen_status FROM cohort_screen").fetchall())
    assert reasons[1004] == "included"  # age 18 stays in
    assert reasons[1005] == "under_18"
    assert reasons[1006] == "died_by_landmark"
    assert reasons[1007] == "left_by_landmark"


def test_death_timestamp_after_discharge_ends_followup_at_discharge(db):
    deathtime, dischtime, event_time, minutes, outcome = db.execute(
        """
        SELECT deathtime, dischtime, death_event_time, followup_minutes, outcome
        FROM cohort
        WHERE hadm_id = 1002
        """
    ).fetchone()
    assert deathtime == datetime(2020, 1, 4, 14, 0)
    assert dischtime == datetime(2020, 1, 4, 12, 0)
    assert event_time == dischtime
    assert minutes == 36 * 60
    assert outcome == "death"


def test_censoring_times(db):
    got = {
        hadm_id: (minutes, outcome)
        for hadm_id, minutes, outcome in db.execute(
            "SELECT hadm_id, followup_minutes, outcome FROM cohort"
        ).fetchall()
    }
    assert got[1001] == (8 * 24 * 60, "censored_discharge")
    assert got[1003] == (28 * 24 * 60, "censored_day30")
    assert got[1004] == (17 * 24 * 60, "censored_discharge")


def test_lab_map_uses_the_blood_items_only(db):
    got = db.execute(
        """
        SELECT itemid, lab_name, label, fluid, category
        FROM lab_map
        ORDER BY itemid
        """
    ).fetchall()
    assert list(got) == EXPECTED_LAB_MAP
    assert db.execute("SELECT COUNT(*) FROM lab_map WHERE itemid = 51082").fetchone()[0] == 0


def test_windows_ignore_later_rows_and_unlinked_rows(db):
    creat_first, creat_last = db.execute(
        """
        SELECT window_name, labevent_id, valuenum, same_day_n_values
        FROM review_rows
        WHERE hadm_id = 1001 AND lab_name = 'creatinine'
        ORDER BY window_name
        """
    ).fetchall()
    assert creat_first == ("first", 1, 1.0, 1)
    assert creat_last == ("last", 3, 4.0, 2)

    sodium = db.execute(
        """
        SELECT labevent_id, valuenum
        FROM review_rows
        WHERE hadm_id = 1001 AND lab_name = 'sodium' AND window_name = 'last'
        """
    ).fetchone()
    assert sodium == (6, 140.0)

    pending_creatinine = db.execute(
        """
        SELECT labevent_id, valuenum, storetime
        FROM review_rows
        WHERE hadm_id = 1004 AND lab_name = 'creatinine' AND window_name = 'last'
        """
    ).fetchone()
    assert pending_creatinine[0] == 15
    assert pending_creatinine[1] == 5.0
    assert pending_creatinine[2] == datetime(2020, 1, 3, 10, 0)

    platelets = db.execute(
        """
        SELECT storetime, valuenum, status
        FROM review_rows
        WHERE hadm_id = 1004 AND lab_name = 'platelets' AND window_name = 'last'
        """
    ).fetchone()
    assert platelets == (None, 150.0, "drawn_not_reported")

    absent = (151, 80, 13, 9, 8, 6, 139)
    for value in absent:
        found = db.execute(
            "SELECT COUNT(*) FROM review_rows WHERE valuenum = ?",
            [value],
        ).fetchone()[0]
        assert found == 0
    assert db.execute(
        "SELECT COUNT(*) FROM review_rows WHERE hadm_id IN (1005, 1006, 1007)"
    ).fetchone()[0] == 0


def test_every_review_row_has_the_hand_assigned_status(db):
    expected = expected_status()
    got = {
        (hadm_id, lab, window): status
        for hadm_id, lab, window, status in db.execute(
            "SELECT hadm_id, lab_name, window_name, status FROM review_rows"
        ).fetchall()
    }
    assert got == expected
    assert len(got) == 4 * 5 * 2


def test_summary_counts_match_the_hand_assigned_rows(db):
    expected = expected_status()
    last = [status for (_hadm, _lab, window), status in expected.items() if window == "last"]
    first = [status for (_hadm, _lab, window), status in expected.items() if window == "first"]
    rows = {
        window: row
        for window, row in [
            (
                window,
                {
                    "drawn": drawn,
                    "pending": pending,
                    "available": available,
                    "conflict": conflict,
                    "missing": missing,
                    "admissions": admissions,
                },
            )
            for window, _rows, drawn, pending, available, conflict, missing, _overlap, admissions in db.execute(
                """
                SELECT
                  window_name,
                  n_admission_lab_rows,
                  n_drawn_by_charttime,
                  n_not_stored_by_landmark,
                  n_available,
                  n_conflicting_same_day,
                  n_no_record,
                  n_not_stored_and_same_day_conflict,
                  n_admissions_with_pending_result
                FROM summary_timing_shift
                """
            ).fetchall()
        ]
    }
    assert rows["last"]["drawn"] == sum(status != "no_record" for status in last) == 9
    assert rows["last"]["pending"] == last.count("drawn_not_reported") == 3
    assert rows["last"]["available"] == 4
    assert rows["last"]["conflict"] == 2
    assert rows["last"]["missing"] == 11
    assert rows["last"]["admissions"] == 2
    assert rows["first"]["pending"] == first.count("drawn_not_reported") == 3
    assert rows["first"]["available"] == 5
    assert rows["first"]["conflict"] == 1

    cohort = db.execute(
        """
        SELECT
          n_patients_in_source,
          n_admissions_in_source,
          n_under_18,
          n_died_by_landmark,
          n_left_by_landmark,
          n_included,
          n_patients,
          n_death_by_day30,
          n_censored_discharge,
          n_censored_day30,
          n_death_timestamp_after_discharge
        FROM summary_cohort
        """
    ).fetchone()
    assert cohort == (7, 7, 1, 1, 1, 4, 4, 1, 2, 1, 1)


def test_report_lag_skips_a_null_storetime(db):
    rows = {
        lab: (n_results, min_minutes, float(median_minutes), max_minutes)
        for lab, n_results, min_minutes, median_minutes, max_minutes in db.execute(
            """
            SELECT lab_name, n_results, min_minutes_after_landmark,
                   median_minutes_after_landmark, max_minutes_after_landmark
            FROM summary_report_lag
            """
        ).fetchall()
    }
    # Platelets on 1004 have a null storetime, so they are pending and not in this table.
    # Lactate was stored 6 hours after the landmark, creatinine 10 hours.
    assert set(rows) == {"all", "creatinine", "lactate"}
    assert rows["lactate"] == (1, 360, 360.0, 360)
    assert rows["creatinine"] == (1, 600, 600.0, 600)
    assert rows["all"][0] == 2
    assert rows["all"][1] == 360
    assert rows["all"][2] == pytest.approx(480)
    assert rows["all"][3] == 600


def test_first_pending_rows_record_the_gap(db):
    rows = db.execute(
        """
        SELECT lab_name, minutes_drawn_before_landmark, minutes_stored_after_landmark
        FROM summary_first_pending
        ORDER BY lab_name
        """
    ).fetchall()
    # Creatinine stored 10 hours after the landmark, lactate 6 hours,
    # platelets drawn and never stored.
    assert rows == [
        ("creatinine", 14 * 60, 10 * 60),
        ("lactate", 6 * 60, 6 * 60),
        ("platelets", 38 * 60, None),
    ]


def test_landmark_sensitivity_on_the_fixture(db):
    # 24 h drops the later draws, so only four labs are in and one platelet
    # storetime is null. 48 h is the main result (9 drawn, 3 not stored).
    # By 72 h the lactate and the late creatinine have been stored, and the
    # null platelet storetime is still pending.
    counts = {
        hours: (included, drawn, pending)
        for hours, included, drawn, pending in db.execute(
            """
            SELECT landmark_hours, n_included, n_drawn_by_charttime, n_not_stored_by_landmark
            FROM summary_landmark_sensitivity
            ORDER BY landmark_hours
            """
        ).fetchall()
    }
    assert counts[24] == (4, 4, 1)
    assert counts[48] == (4, 9, 3)
    assert counts[72] == (4, 9, 1)

    main = db.execute(
        """
        SELECT n_drawn_by_charttime, n_not_stored_by_landmark
        FROM summary_timing_shift
        WHERE window_name = 'last'
        """
    ).fetchone()
    assert (counts[48][1], counts[48][2]) == tuple(main)

    lactate = dict(
        db.execute(
            """
            SELECT landmark_hours, status
            FROM sensitivity_review
            WHERE hadm_id = 1002 AND lab_name = 'lactate'
            """
        ).fetchall()
    )
    assert lactate == {24: "no_record", 48: "drawn_not_reported", 72: "available"}

    sodium = dict(
        db.execute(
            """
            SELECT landmark_hours, status
            FROM sensitivity_review
            WHERE hadm_id = 1001 AND lab_name = 'sodium'
            """
        ).fetchall()
    )
    # At 72 h the later sodium on the same calendar day enters the window,
    # so a day that looked unique at 48 h becomes a conflict.
    assert sodium == {24: "no_record", 48: "available", 72: "conflicting_same_day"}

    by_lab = {
        (hours, lab): (drawn, pending)
        for hours, lab, drawn, pending in db.execute(
            """
            SELECT landmark_hours, lab_name, n_drawn_by_charttime, n_not_stored_by_landmark
            FROM summary_landmark_by_lab
            """
        ).fetchall()
    }
    assert by_lab[(24, "platelets")] == (1, 1)
    assert by_lab[(24, "lactate")] == (0, 0)
    assert by_lab[(48, "creatinine")] == (2, 1)
    assert by_lab[(72, "creatinine")] == (2, 0)
    assert by_lab[(72, "platelets")] == (2, 1)


def test_reporting_delay_quartiles_on_the_fixture(db):
    rows = {
        lab: (n, neg, float(q25), float(median), float(q75), float(iqr))
        for lab, n, neg, q25, median, q75, iqr in db.execute(
            """
            SELECT lab_name, n_results, n_stored_before_draw,
                   q25_hours, median_hours, q75_hours, iqr_hours
            FROM summary_reporting_delay
            """
        ).fetchall()
    }
    # Sorted creatinine delays are five 2 hour gaps and one 24 hour gap.
    # The quartiles stay at 2 hours. The 24 hour gap is outside the IQR.
    assert rows["creatinine"] == (6, 0, 2.0, 2.0, 2.0, 0.0)
    assert rows["hemoglobin"] == (3, 0, 2.0, 2.0, 2.0, 0.0)
    assert rows["platelets"] == (1, 0, 1.0, 1.0, 1.0, 0.0)
    # Sodium delays 0, 1, 1, 1 hours. q25 interpolates to 0.75.
    assert rows["sodium"] == (4, 0, 0.75, 1.0, 1.0, 0.25)
    # Lactate delays 1 and 12 hours.
    assert rows["lactate"] == (2, 0, 3.75, 6.5, 9.25, 5.5)
    # All 16 measured delays. The null platelet storetime is not in this table.
    assert rows["all"] == (16, 0, 1.0, 2.0, 2.0, 1.0)


def test_kaplan_meier_on_the_fixture_cohort(db, tmp_path):
    curve = write_kaplan_meier(db, tmp_path / "km.csv")
    assert [(row["time_minutes"], row["n_at_risk"], row["n_deaths"], row["survival"]) for row in curve] == [
        (0, 4, 0, "1.000000"),
        (2160, 4, 1, "0.750000"),
    ]


def test_sensitivity_figure_writes_a_png(db, tmp_path):
    dest = tmp_path / "landmark_sensitivity.png"
    write_sensitivity_figure(db, dest)
    payload = dest.read_bytes()
    assert payload[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(payload) > 1000


def test_kaplan_meier_drops_people_censored_before_a_later_death():
    curve = kaplan_meier([(10, 1), (5, 0), (20, 1), (40, 0)])
    by_time = {row["time_minutes"]: row for row in curve}
    assert by_time[10]["n_at_risk"] == 3
    assert by_time[10]["n_deaths"] == 1
    assert float(by_time[10]["survival"]) == pytest.approx(2 / 3)
    assert by_time[20]["n_at_risk"] == 2
    assert float(by_time[20]["survival"]) == pytest.approx(1 / 3)
