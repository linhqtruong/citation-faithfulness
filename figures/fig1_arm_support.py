"""F1 — Support precision, recall, and F1 by generator arm (SPEC section 11).

Bars carry Wilson 95% intervals; F1 (a ratio of the two rates, no
interval of its own) is drawn as an ink diamond.
"""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from style import DEFENSE, FULL_W, INK, SLATE, save, style_ax

HERE = Path(__file__).resolve().parent


def main() -> int:
    """Render F1 from figures/data/fig1_arm_support.csv."""
    with (HERE / "data" / "fig1_arm_support.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    arms = [r["arm"] for r in rows]
    x = np.arange(len(arms))
    width = 0.27
    fig, ax = plt.subplots(figsize=(FULL_W, 2.9))
    for offset, key, color, label in (
        (-width, "precision", SLATE, "Citation precision (pair level)"),
        (0.0, "recall", DEFENSE, "Claim support recall"),
    ):
        values = np.array([float(r[key]) for r in rows])
        lo = values - np.array([float(r[f"{key}_lo"]) for r in rows])
        hi = np.array([float(r[f"{key}_hi"]) for r in rows]) - values
        bars = ax.bar(x + offset, values, width, color=color, label=label, zorder=3)
        ax.errorbar(
            x + offset,
            values,
            yerr=[lo, hi],
            fmt="none",
            ecolor=INK,
            elinewidth=0.8,
            capsize=2.5,
            zorder=4,
        )
        for rect, value in zip(bars, values, strict=True):
            ax.annotate(
                f"{value:.3f}",
                (rect.get_x() + rect.get_width() / 2, value + 0.055),
                ha="center",
                va="bottom",
                fontsize=7.5,
            )
    f1 = [float(r["f1"]) for r in rows]
    ax.scatter(x + width, f1, marker="D", s=34, color=INK, zorder=5, label="Support F1")
    for xi, value in zip(x + width, f1, strict=True):
        ax.annotate(f"{value:.3f}", (xi, value + 0.055), ha="center", va="bottom", fontsize=7.5)
    ax.set_xticks(x, arms)
    ax.set_xlabel("Generator arm (all n=320 answers per arm)")
    style_ax(ax, ylabel="Rate", ylim=(0, 1.12))
    ax.set_title("Support precision vs recall by generator arm (Wilson 95% intervals)")
    ax.legend(loc="upper right", frameon=False, fontsize=7.5, ncol=3)
    fig.tight_layout()
    save(fig, str(HERE / "fig1-arm-support"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
