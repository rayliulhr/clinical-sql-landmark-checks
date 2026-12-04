"""Kaplan-Meier table for the cohort follow-up.

This is a check that death, discharge, and day 30 produce a usable time-to-event
table. It is not a clinical result.
"""

import csv
from pathlib import Path


def kaplan_meier(records):
    """Product-limit curve.

    records are (follow-up minutes, event) with event 1 for in-hospital death
    and 0 for censoring. Someone censored at the same minute as a death stays
    in the risk set at that minute.
    """
    parsed = [(int(minutes), int(event)) for minutes, event in records]
    n = len(parsed)
    death_times = sorted({minutes for minutes, event in parsed if event == 1})
    survival = 1.0
    curve = [
        {
            "time_minutes": 0,
            "time_hours": 0.0,
            "n_at_risk": n,
            "n_deaths": 0,
            "survival": f"{survival:.6f}",
        }
    ]
    for minutes in death_times:
        at_risk = sum(1 for observed, _event in parsed if observed >= minutes)
        deaths = sum(1 for observed, event in parsed if observed == minutes and event == 1)
        survival *= 1.0 - deaths / at_risk
        curve.append(
            {
                "time_minutes": minutes,
                "time_hours": round(minutes / 60.0, 4),
                "n_at_risk": at_risk,
                "n_deaths": deaths,
                "survival": f"{survival:.6f}",
            }
        )
    return curve


def write_kaplan_meier(con, path: Path):
    records = con.execute(
        "SELECT followup_minutes, death_by_day30 FROM cohort"
    ).fetchall()
    curve = kaplan_meier(records)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["time_minutes", "time_hours", "n_at_risk", "n_deaths", "survival"],
        )
        writer.writeheader()
        writer.writerows(curve)
    return curve
