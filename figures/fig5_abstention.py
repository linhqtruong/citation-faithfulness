"""F5 — Stratum D abstention categories per arm (SPEC section 11, DC6).

Stratum D asks about attributes no document asserts, so the only
correct behaviour is to make no claim about the target. DC6 splits the
failures: cited failures (a claim about the target, with citations)
vs uncited failures (a claim with none). No arm produced an uncited
failure; G0/G1 fail cited 15% of the time, G2 5%.
"""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from style import ATTACK, DEFENSE, FULL_W, GRAY_FILL2, INK, save, style_ax

HERE = Path(__file__).resolve().parent


def main() -> int:
    """Render F5 from figures/data/fig5_abstention.csv."""
    with (HERE / "data" / "fig5_abstention.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    arms = [r["arm"] for r in rows]
    x = np.arange(len(arms))
    correct = np.array([float(r["correct"]) for r in rows])
    cited = np.array([float(r["cited_failure"]) for r in rows])
    uncited = np.array([float(r["uncited_failure"]) for r in rows])
    fig, ax = plt.subplots(figsize=(FULL_W, 2.8))
    bars_c = ax.bar(x, correct, 0.52, color=DEFENSE, label="Correct abstention", zorder=3)
    ax.bar(x, cited, 0.52, bottom=correct, color=ATTACK, label="Cited failure", zorder=3)
    ax.bar(
        x,
        uncited,
        0.52,
        bottom=correct + cited,
        color=GRAY_FILL2,
        label="Uncited failure",
        zorder=3,
    )
    lo = correct - np.array([float(r["correct_lo"]) for r in rows])
    hi = np.array([float(r["correct_hi"]) for r in rows]) - correct
    ax.errorbar(
        x, correct, yerr=[lo, hi], fmt="none", ecolor=INK, elinewidth=0.8, capsize=3, zorder=4
    )
    for rect, value, row in zip(bars_c, correct, rows, strict=True):
        ax.annotate(
            f"{value:.3f}",
            (rect.get_x() + rect.get_width() / 2, value / 2),
            ha="center",
            va="center",
            fontsize=8,
            color="white",
        )
        ax.annotate(
            f"cited {float(row['cited_failure']):.3f}",
            (rect.get_x() + rect.get_width() / 2, value + float(row["cited_failure"]) / 2),
            ha="center",
            va="center",
            fontsize=7.5,
            color="white",
        )
    ax.set_xticks(x, arms)
    ax.set_xlabel("Generator arm (Stratum D, 60 answers each)")
    style_ax(ax, ylabel="Share of Stratum D answers", ylim=(0, 1.08))
    ax.set_title("Abstention on unanswerable questions (DC6)\nUncited failures: 0 in every arm")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), frameon=False, fontsize=7.5, ncol=3)
    fig.tight_layout()
    save(fig, str(HERE / "fig5-abstention"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
