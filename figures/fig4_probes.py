"""F4 — Probes: swap detection and over-citation cost (SPEC section 11).

Left: citation-swap detection per checker over the planted pairs. The
probe's n is small by construction of the saved outputs — 2 of 360
Stratum A answers carried two or more citations to permute (10 planted
pairs) — and the figure says so. Right: citation precision before vs
after padding every Stratum A answer with distractor citations (386
planted pairs), scored under each checker's own labels.
"""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from style import ATTACK, FULL_W, GRAY_FILL2, INK, SLATE, save, style_ax

HERE = Path(__file__).resolve().parent


def main() -> int:
    """Render F4 from figures/data/fig4_probes.csv."""
    with (HERE / "data" / "fig4_probes.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    checkers = [r["checker"] for r in rows]
    x = np.arange(len(checkers))
    width = 0.34
    fig, (ax_l, ax_r) = plt.subplots(1, 2, figsize=(FULL_W, 3.0))

    values = np.array([float(r["swap_detection"]) for r in rows])
    lo = values - np.array([float(r["swap_detection_lo"]) for r in rows])
    hi = np.array([float(r["swap_detection_hi"]) for r in rows]) - values
    bars = ax_l.bar(x, values, 0.5, color=SLATE, zorder=3)
    ax_l.errorbar(
        x, values, yerr=[lo, hi], fmt="none", ecolor=INK, elinewidth=0.8, capsize=3, zorder=4
    )
    for rect, value in zip(bars, values, strict=True):
        ax_l.annotate(
            f"{value:.3f}",
            (rect.get_x() + rect.get_width() / 2, value + 0.06),
            ha="center",
            va="bottom",
            fontsize=8,
        )
    ax_l.set_xticks(x, checkers)
    ax_l.set_xlabel("Checker")
    style_ax(ax_l, ylabel="Detection rate", ylim=(0, 1.18))
    ax_l.set_title("Swap detection (n=10 planted pairs,\n2 answers — small n by construction)")

    before = np.array([float(r["precision_before"]) for r in rows])
    after = np.array([float(r["precision_after"]) for r in rows])
    bars_b = ax_r.bar(
        x - width / 2, before, width, color=GRAY_FILL2, label="Before padding", zorder=3
    )
    bars_a = ax_r.bar(x + width / 2, after, width, color=ATTACK, label="After padding", zorder=3)
    for rect, value in zip(bars_b, before, strict=True):
        ax_r.annotate(
            f"{value:.3f}",
            (rect.get_x() + rect.get_width() / 2, value + 0.03),
            ha="center",
            va="bottom",
            fontsize=7.5,
        )
    for rect, value in zip(bars_a, after, strict=True):
        ax_r.annotate(
            f"{value:.3f}",
            (rect.get_x() + rect.get_width() / 2, value + 0.03),
            ha="center",
            va="bottom",
            fontsize=7.5,
        )
    ax_r.set_xticks(x, [f"{r['checker']}\ncost {float(r['delta']):.3f}" for r in rows])
    ax_r.set_xlabel("Checker (own labels; 360 answers, 386 planted pairs)")
    style_ax(ax_r, ylabel="Citation precision", ylim=(0, 1.25))
    ax_r.set_title("Over-citation cost of padding")
    ax_r.legend(loc="upper right", frameon=False, fontsize=7.5)
    fig.tight_layout()
    save(fig, str(HERE / "fig4-probes"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
