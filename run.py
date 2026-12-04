"""Download the MIMIC-IV demo, load it into DuckDB, and write aggregate results."""

import argparse
import sys
from pathlib import Path

import duckdb

from analysis.cohort_check import write_kaplan_meier
from analysis.plot_sensitivity import write_sensitivity_figure
from download_data import download_demo
from pipeline import EXPECTED_LAB_MAP, run_sql

ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "data" / "raw"
HOSP_DIR = RAW_DIR / "hosp"
DB_PATH = ROOT / "data" / "mimic_iv_demo.duckdb"
RESULTS = ROOT / "results"
SQL_DIR = ROOT / "sql"

SOURCE_TABLES = ("patients", "admissions", "labevents", "d_labitems")

EXPORTS = {
    "summary_cohort": "SELECT * FROM summary_cohort",
    "summary_timing_shift": "SELECT * FROM summary_timing_shift ORDER BY window_name",
    "summary_by_status": """
        SELECT window_name, lab_name, status, n
        FROM summary_by_status
        ORDER BY window_name, lab_name, status
    """,
    "summary_report_lag": """
        SELECT *
        FROM summary_report_lag
        ORDER BY CASE WHEN lab_name = 'all' THEN 0 ELSE 1 END, lab_name
    """,
    "summary_first_pending": """
        SELECT lab_name, minutes_drawn_before_landmark, minutes_stored_after_landmark
        FROM summary_first_pending
        ORDER BY lab_name, minutes_drawn_before_landmark
    """,
    "summary_landmark_sensitivity": """
        SELECT *
        FROM summary_landmark_sensitivity
        ORDER BY landmark_hours
    """,
    "summary_landmark_by_lab": """
        SELECT *
        FROM summary_landmark_by_lab
        ORDER BY landmark_hours, lab_name
    """,
    "summary_reporting_delay": """
        SELECT *
        FROM summary_reporting_delay
        ORDER BY CASE WHEN lab_name = 'all' THEN 0 ELSE 1 END, lab_name
    """,
    "cohort": "SELECT * FROM cohort ORDER BY hadm_id",
    "cohort_screen": "SELECT * FROM cohort_screen ORDER BY hadm_id",
    "review_rows": """
        SELECT *
        FROM review_rows
        ORDER BY hadm_id, lab_name, window_name
    """,
    "lab_windows": """
        SELECT *
        FROM lab_windows
        ORDER BY hadm_id, lab_name, window_name
    """,
}


def load_hosp(con, hosp_dir: Path) -> None:
    for name in SOURCE_TABLES:
        path = hosp_dir / f"{name}.csv.gz"
        if not path.exists():
            raise SystemExit(f"Missing {path}. Run python download_data.py first.")
        con.execute(
            f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM read_csv_auto(?)",
            [str(path)],
        )


def export_query(con, query: str, path: Path) -> None:
    dest = path.as_posix().replace("'", "''")
    con.execute(f"COPY ({query}) TO '{dest}' (HEADER, DELIMITER ',')")


def check_lab_map(con) -> None:
    got = con.execute(
        """
        SELECT itemid, lab_name, label, fluid, category
        FROM lab_map
        ORDER BY itemid
        """
    ).fetchall()
    if list(got) != EXPECTED_LAB_MAP:
        raise SystemExit(
            "lab_map does not match the five blood items in d_labitems:\n"
            + "\n".join(str(row) for row in got)
        )


def check_screen_adds_up(con) -> None:
    row = con.execute(
        """
        SELECT
          n_admissions_in_source,
          n_under_18,
          n_died_by_landmark,
          n_left_by_landmark,
          n_included,
          n_death_by_day30,
          n_censored_discharge,
          n_censored_day30
        FROM summary_cohort
        """
    ).fetchone()
    screened = row[1] + row[2] + row[3] + row[4]
    outcomes = row[5] + row[6] + row[7]
    if screened != row[0] or outcomes != row[4]:
        raise SystemExit(f"Cohort counts do not add up: {row}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Use files already stored in data/raw.",
    )
    args = parser.parse_args()
    if not args.skip_download:
        download_demo(RAW_DIR)

    RESULTS.mkdir(parents=True, exist_ok=True)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))
    try:
        load_hosp(con, HOSP_DIR)
        run_sql(con, SQL_DIR)
        check_lab_map(con)
        check_screen_adds_up(con)
        check_sensitivity_matches_48h(con)
        for name, query in EXPORTS.items():
            export_query(con, query, RESULTS / f"{name}.csv")
        write_kaplan_meier(con, RESULTS / "km_overall.csv")
        write_sensitivity_figure(con, RESULTS / "landmark_sensitivity.png")
        _print_summary(con)
    finally:
        con.close()


def check_sensitivity_matches_48h(con) -> None:
    """The 48 hour sensitivity row is the same check as the main last window."""
    row = con.execute(
        """
        SELECT
          s.n_included,
          c.n_included,
          s.n_drawn_by_charttime,
          t.n_drawn_by_charttime,
          s.n_not_stored_by_landmark,
          t.n_not_stored_by_landmark
        FROM summary_landmark_sensitivity AS s
        CROSS JOIN summary_cohort AS c
        CROSS JOIN summary_timing_shift AS t
        WHERE s.landmark_hours = 48
          AND t.window_name = 'last'
        """
    ).fetchone()
    if row is None or row[0] != row[1] or row[2] != row[3] or row[4] != row[5]:
        raise SystemExit(f"48 hour sensitivity does not match the main last-draw count: {row}")


def _print_summary(con) -> None:
    cohort = con.execute(
        """
        SELECT
          n_patients_in_source,
          n_admissions_in_source,
          n_included,
          n_patients,
          n_death_by_day30,
          n_censored_discharge,
          n_censored_day30
        FROM summary_cohort
        """
    ).fetchone()
    shifts = con.execute(
        """
        SELECT window_name, n_drawn_by_charttime, n_not_stored_by_landmark,
               n_admissions_with_pending_result
        FROM summary_timing_shift
        ORDER BY window_name
        """
    ).fetchall()
    print(
        f"Cohort: {cohort[2]} admissions from {cohort[3]} patients "
        f"({cohort[0]} patients and {cohort[1]} admissions in the file)."
    )
    print(
        f"By day 30: {cohort[4]} in-hospital deaths, "
        f"{cohort[5]} censored at discharge, {cohort[6]} censored at day 30."
    )
    for window_name, drawn, pending, admissions in shifts:
        noun = "admission" if admissions == 1 else "admissions"
        print(
            f"{window_name}: {pending} of {drawn} charttime-available labs "
            f"were not stored by the landmark "
            f"({admissions} {noun})."
        )
    landmarks = con.execute(
        """
        SELECT landmark_hours, n_included, n_drawn_by_charttime, n_not_stored_by_landmark
        FROM summary_landmark_sensitivity
        ORDER BY landmark_hours
        """
    ).fetchall()
    for hours, included, drawn, pending in landmarks:
        print(f"{hours} h: {pending} of {drawn} not stored yet ({included} stays).")
    delays = con.execute(
        """
        SELECT lab_name, n_results, q25_hours, median_hours, q75_hours, iqr_hours
        FROM summary_reporting_delay
        ORDER BY CASE WHEN lab_name = 'all' THEN 0 ELSE 1 END, lab_name
        """
    ).fetchall()
    for lab, n, q25, med, q75, iqr in delays:
        print(f"delay {lab}: n={n} median={med}h IQR={iqr}h ({q25} to {q75})")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as exc:
        if exc.code not in (0, None):
            print(exc, file=sys.stderr)
        raise
