"""House style for the citation-faithfulness paper figures (Project 11).

Palette semantics (consistent with Papers 01/02 and Project 09):
  ink / slate   -- text, structure, neutral elements
  attack (red)  -- failures, contradictions, unsupported content
  defense(teal) -- verified / supported quantities
  grays         -- neutral fills and secondary structure
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# ---------------------------------------------------------------- palette
INK = "#232B33"  # near-black slate: primary text
SLATE = "#3D4A57"  # deep slate: box edges, headings
SLATE_MID = "#6E7B88"  # secondary text / arrows
GRAY_LINE = "#B9C1C9"  # light structure lines
GRAY_FILL = "#EEF1F4"  # neutral light fill
GRAY_FILL2 = "#E2E7EC"  # slightly deeper neutral fill
WHITE = "#FFFFFF"

ATTACK = "#A63D40"  # muted red: contradiction / failure semantics
ATTACK_BG = "#F6E9E7"  # pale red tint fill
DEFENSE = "#2E7D74"  # muted teal: supported / verified semantics
DEFENSE_BG = "#E4EFED"  # pale teal tint fill

# ---------------------------------------------------------------- fonts
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 8.0,
        "text.color": INK,
        "axes.edgecolor": SLATE,
        "axes.labelcolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "svg.fonttype": "none",
        "axes.titlesize": 9.0,
        "axes.titleweight": "bold",
    }
)

FULL_W = 7.0  # full-width figure width (in)
COL_W = 3.4  # single-column width (in)


def save(fig, stem):
    """Save a figure as 300-dpi PNG + PDF + SVG at its designed size."""
    fig.savefig(f"{stem}.png", dpi=300)
    fig.savefig(f"{stem}.pdf")
    fig.savefig(f"{stem}.svg")
    plt.close(fig)


def style_ax(ax, ylabel=None, ylim=None):
    """Apply the house axis treatment: light grid, no top/right spines."""
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color=GRAY_LINE, linewidth=0.5, alpha=0.6)
    ax.set_axisbelow(True)
    if ylabel:
        ax.set_ylabel(ylabel)
    if ylim:
        ax.set_ylim(*ylim)
    return ax
