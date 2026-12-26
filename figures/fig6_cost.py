"""F6 — Cost per verified claim (SPEC section 11).

Left: per-arm generation tokens per verified claim against claim
support recall. G2 verifies zero claims, so its cost per verified
claim is undefined — it sits on the axis floor, annotated, never
plotted at a fabricated coordinate. Right: the pooled accounting —
generation alone (539.0 tokens per verified claim) and generation +
the C3 judge (849.5); C1 and C2 cost no tokens at all.
"""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from style import ATTACK, DEFENSE, FULL_W, INK, SLATE, SLATE_MID, save, style_ax

HERE = Path(__file__).resolve().parent


def main() -> int:
    """Render F6 from figures/data/fig6_cost.csv."""
    with (HERE / "data" / "fig6_cost.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    per_arm = [r for r in rows if r["arm"] in ("G0", "G1", "G2")]
    pooled = [r for r in rows if r["arm"].startswith("ALL")]
    fig, (ax_l, ax_r) = plt.subplots(
        1, 2, figsize=(FULL_W, 3.0), gridspec_kw={"width_ratios": [1.2, 1]}
    )

    placements = {"G0": (0, 0.045, "bottom"), "G1": (0, -0.045, "top")}
    for row in per_arm:
        recall = float(row["recall"])
        if row["tokens_per_verified_claim"] == "":
            ax_l.annotate(
                "G2: 0 verified claims\n(cost per verified claim undefined)",
                (55, 0.03),
                fontsize=7.5,
                color=ATTACK,
                ha="left",
                va="bottom",
            )
            ax_l.scatter([55], [0.0], marker="x", s=55, color=ATTACK, zorder=4)
            continue
        cost = float(row["tokens_per_verified_claim"])
        ax_l.scatter([cost], [recall], s=64, color=DEFENSE, edgecolor=INK, zorder=4)
        dx, dy, va = placements[row["arm"]]
        ax_l.annotate(
            f"{row['arm']} · {cost:.1f} tok / verified claim",
            (cost + dx, recall + dy),
            fontsize=8,
            ha="center",
            va=va,
        )
    ax_l.set_xlim(0, 620)
    ax_l.set_xlabel("Generation tokens per verified claim (per arm)")
    style_ax(ax_l, ylabel="Claim support recall", ylim=(0, 0.85))
    ax_l.set_title("Cost vs recall by arm")

    labels = ["Generation\nonly", "Generation\n+ C3 judge"]
    totals = [float(r["tokens_per_verified_claim"]) for r in pooled]
    gen_share = totals[0]
    c3_share = totals[1] - totals[0]
    y = np.arange(len(labels))
    ax_r.barh(y[0], gen_share, 0.5, color=SLATE, zorder=3)
    ax_r.barh(y[1], gen_share, 0.5, color=SLATE, zorder=3)
    ax_r.barh(y[1], c3_share, 0.5, left=gen_share, color=SLATE_MID, zorder=3)
    ax_r.annotate(
        f"{totals[0]:.1f}",
        (gen_share / 2, y[0]),
        ha="center",
        va="center",
        fontsize=8,
        color="white",
    )
    ax_r.annotate(
        f"gen {gen_share:.1f}",
        (gen_share / 2, y[1]),
        ha="center",
        va="center",
        fontsize=8,
        color="white",
    )
    ax_r.annotate(
        f"C3 {c3_share:.1f}",
        (gen_share + c3_share / 2, y[1]),
        ha="center",
        va="center",
        fontsize=8,
        color="white",
    )
    ax_r.annotate(
        f"= {totals[1]:.1f}",
        (totals[1] + 18, y[1]),
        ha="left",
        va="center",
        fontsize=8,
    )
    ax_r.set_yticks(y, labels)
    ax_r.invert_yaxis()
    ax_r.set_xlim(0, 980)
    ax_r.set_xlabel("Tokens per verified claim (pooled)")
    ax_r.spines[["top", "right"]].set_visible(False)
    ax_r.grid(axis="x", color="#B9C1C9", linewidth=0.5, alpha=0.6)
    ax_r.set_axisbelow(True)
    ax_r.set_title("Pooled cost per verified claim\n(C1 and C2: 0 tokens)")
    fig.tight_layout()
    save(fig, str(HERE / "fig6-cost"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
