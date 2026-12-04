"""One bar chart of the landmark sensitivity check."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def write_sensitivity_figure(con, path: Path) -> None:
    rows = con.execute(
        """
        SELECT
          landmark_hours,
          n_included,
          n_drawn_by_charttime,
          n_not_stored_by_landmark
        FROM summary_landmark_sensitivity
        ORDER BY landmark_hours
        """
    ).fetchall()
    if len(rows) != 3:
        raise SystemExit(f"Expected 3 landmark rows for the figure, found {len(rows)}")

    labels = [f"{hours} h\n{included} stays" for hours, included, _drawn, _pending in rows]
    pending = [row[3] for row in rows]
    drawn = [row[2] for row in rows]
    percents = [100.0 * n / m if m else 0.0 for n, m in zip(pending, drawn)]

    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    bars = ax.bar(labels, percents, width=0.62, color="#3d5a80")
    ax.set_ylabel("Percent of drawn labs not stored yet")
    ax.set_title("Last draw before the landmark")
    top = max(percents) if percents else 1
    ax.set_ylim(0, max(top * 1.35, 5))
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(length=0)
    for bar, n, m in zip(bars, pending, drawn):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + top * 0.04,
            f"{n} of {m}",
            ha="center",
            va="bottom",
            fontsize=9,
            color="#1f2a33",
        )
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=140, facecolor="white")
    plt.close(fig)
