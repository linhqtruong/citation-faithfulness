"""F3 — Checker bake-off against the deterministic truth (SPEC section 11).

Supports precision / supports recall / contradiction recall per
checker, Wilson 95% intervals, Cohen's kappa annotated per checker.
C2 is the truth mechanism itself (agreement 1.000 by construction);
C1 never predicts contradiction, so its contradiction recall is 0.000
by construction; C3 is the measured LLM judge.
"""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from style import ATTACK, DEFENSE, FULL_W, INK, SLATE, save, style_ax

HERE = Path(__file__).resolve().parent


def main() -> int:
    """Render F3 from figures/data/fig3_checkers.csv."""
    with (HERE / "data" / "fig3_checkers.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    checkers = [r["checker"] for r in rows]
    x = np.arange(len(checkers))
    width = 0.26
    fig, ax = plt.subplots(figsize=(FULL_W, 3.0))
    for offset, key, color, label in (
        (-width, "supports_precision", SLATE, "Supports precision"),
        (0.0, "supports_recall", DEFENSE, "Supports recall"),
        (width, "contradiction_recall", ATTACK, "Contradiction recall"),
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
    ax.set_xticks(
        x,
        [
            f"C1 lexical (never predicts contradiction)\nκ = {float(rows[0]['kappa']):.3f}",
            f"C2 decider (truth by construction)\nκ = {float(rows[1]['kappa']):.3f}",
            f"C3 LLM judge (measured)\nκ = {float(rows[2]['kappa']):.3f}",
        ],
    )
    ax.set_xlabel("Checker (1,635 pairs each)")
    style_ax(ax, ylabel="Rate", ylim=(0, 1.16))
    ax.set_title("Checker bake-off: what each checker can and cannot catch", pad=26)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), frameon=False, fontsize=7.5, ncol=3)
    fig.tight_layout()
    save(fig, str(HERE / "fig3-checkers"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
