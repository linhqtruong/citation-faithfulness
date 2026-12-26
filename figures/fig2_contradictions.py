"""F2 — The contradiction story: pair outcome splits per arm and stratum.

Left: each arm's claim-citation pairs split supports / non-support /
contradicts (DC3 kept separate, never merged). Right: contradiction
counts by stratum — G1's verification instruction manufactures
contradicting pairs everywhere; G0 produces essentially none.
"""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from style import ATTACK, DEFENSE, FULL_W, GRAY_FILL2, INK, SLATE_MID, save, style_ax

HERE = Path(__file__).resolve().parent


def main() -> int:
    """Render F2 from figures/data/fig2_pair_splits.csv."""
    with (HERE / "data" / "fig2_pair_splits.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    arms = ["G0", "G1", "G2"]
    overall = {r["arm"]: r for r in rows if r["stratum"] == "ALL"}
    strata = ["A", "B", "C", "D"]

    fig, (ax_l, ax_r) = plt.subplots(
        1, 2, figsize=(FULL_W, 3.0), gridspec_kw={"width_ratios": [1, 1.25]}
    )
    y = np.arange(len(arms))
    for ax_i, arm in zip(y, arms, strict=True):
        total = int(overall[arm]["pairs"])
        s = int(overall[arm]["supports"]) / total
        ns = int(overall[arm]["non_support"]) / total
        c = int(overall[arm]["contradicts"]) / total
        ax_l.barh(ax_i, s, color=DEFENSE, zorder=3)
        ax_l.barh(ax_i, ns, left=s, color=GRAY_FILL2, zorder=3)
        ax_l.barh(ax_i, c, left=s + ns, color=ATTACK, zorder=3)
        if int(overall[arm]["supports"]) > 0:
            ax_l.annotate(
                f"S {int(overall[arm]['supports'])}",
                (s / 2, ax_i),
                ha="center",
                va="center",
                fontsize=7.5,
                color="white",
            )
        ax_l.annotate(
            f"NS {int(overall[arm]['non_support'])}",
            (s + ns / 2, ax_i),
            ha="center",
            va="center",
            fontsize=7.5,
            color=INK,
        )
        c_count = int(overall[arm]["contradicts"])
        if c_count > 0 and c >= 0.06:
            ax_l.annotate(
                f"C {c_count}",
                (s + ns + c / 2, ax_i),
                ha="center",
                va="center",
                fontsize=7.5,
                color="white",
            )
        elif c_count > 0:
            ax_l.annotate(
                f"C {c_count}",
                (0.995, ax_i),
                ha="right",
                va="center",
                fontsize=7.5,
                color=ATTACK,
            )
    ax_l.set_yticks(y, arms)
    ax_l.invert_yaxis()
    ax_l.set_xlim(0, 1.0)
    ax_l.set_xlabel("Share of claim-citation pairs")
    ax_l.set_title("Pair outcomes by arm (counts labelled)")
    ax_l.spines[["top", "right"]].set_visible(False)
    ax_l.grid(axis="x", color="#B9C1C9", linewidth=0.5, alpha=0.6)
    ax_l.set_axisbelow(True)

    x = np.arange(len(strata))
    width = 0.26
    colors = {"G0": SLATE_MID, "G1": ATTACK, "G2": "#D8A7A0"}
    for i, arm in enumerate(arms):
        counts = [
            int(next(r for r in rows if r["arm"] == arm and r["stratum"] == s)["contradicts"])
            for s in strata
        ]
        bars = ax_r.bar(x + (i - 1) * width, counts, width, color=colors[arm], label=arm, zorder=3)
        for rect, value in zip(bars, counts, strict=True):
            ax_r.annotate(
                str(value),
                (rect.get_x() + rect.get_width() / 2, value + 0.7),
                ha="center",
                va="bottom",
                fontsize=7.5,
            )
    ax_r.set_xticks(x, [f"Stratum {s}" for s in strata])
    ax_r.set_xlabel("Question stratum")
    style_ax(ax_r, ylabel="Contradicting pairs", ylim=(0, 46))
    ax_r.set_title("Contradictions live in G1 (and in G2's collapse)")
    ax_r.legend(loc="upper right", frameon=False, fontsize=7.5, title="Arm")
    fig.tight_layout()
    save(fig, str(HERE / "fig2-contradictions"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
