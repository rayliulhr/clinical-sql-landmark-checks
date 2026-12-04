"""Run the landmark SQL scripts in order."""

from pathlib import Path

SQL_FILES = (
    "01_cohort.sql",
    "02_lab_windows.sql",
    "03_review_rows.sql",
    "04_summary.sql",
    "05_landmark_sensitivity.sql",
    "06_reporting_delay.sql",
)

# Labels below are the d_labitems text for these itemids in MIMIC-IV demo 2.2.
# run.py stops if the loaded dictionary does not match, so a wrong item cannot
# silently pass as creatinine, hemoglobin, platelets, sodium, or lactate.
EXPECTED_LAB_MAP = [
    (50813, "lactate", "Lactate", "Blood", "Blood Gas"),
    (50912, "creatinine", "Creatinine", "Blood", "Chemistry"),
    (50983, "sodium", "Sodium", "Blood", "Chemistry"),
    (51222, "hemoglobin", "Hemoglobin", "Blood", "Hematology"),
    (51265, "platelets", "Platelet Count", "Blood", "Hematology"),
]


def _code_without_comments(statement: str) -> str:
    kept = []
    for line in statement.splitlines():
        if "--" in line:
            line = line.split("--", 1)[0]
        kept.append(line)
    return "\n".join(kept).strip()


def iter_statements(sql: str):
    """Split a script on semicolons, leaving semicolons inside quotes alone."""
    current = []
    i = 0
    n = len(sql)
    in_single = False
    while i < n:
        ch = sql[i]
        if in_single:
            current.append(ch)
            if ch == "'":
                if i + 1 < n and sql[i + 1] == "'":
                    current.append("'")
                    i += 2
                    continue
                in_single = False
            i += 1
            continue
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            while i < n and sql[i] != "\n":
                current.append(sql[i])
                i += 1
            continue
        if ch == "'":
            in_single = True
            current.append(ch)
            i += 1
            continue
        if ch == ";":
            statement = "".join(current).strip()
            if _code_without_comments(statement):
                yield statement
            current = []
            i += 1
            continue
        current.append(ch)
        i += 1
    tail = "".join(current).strip()
    if _code_without_comments(tail):
        yield tail


def run_sql(con, sql_dir: Path) -> None:
    for name in SQL_FILES:
        script = (sql_dir / name).read_text()
        for statement in iter_statements(script):
            con.execute(statement)
