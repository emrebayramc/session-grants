#!/usr/bin/env python3
"""Draw the paper's figures from results/summary.json and results/adaptive.json."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
R = json.loads((ROOT / "results/summary.json").read_text())
G = json.loads((ROOT / "results/adaptive.json").read_text())["single"]
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
SERIES = [("haiku", "Haiku", "#257de0", "o"), ("sonnet", "Sonnet", "#f47230", "s"), ("gpt", "GPT", "#4a3aa7", "D")]
plt.rcParams.update({"font.family": "Helvetica", "font.size": 8, "svg.fonttype": "none", "text.color": INK,
                     "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK, "axes.edgecolor": GRID})


def dots(ax, labels, get, xlabel):
    """Dot and 95 percent interval, one row per label, one dodge per model."""
    for i in range(len(labels)):
        for j, (model, name, color, marker) in enumerate(SERIES):
            v, y = get(model, i), i + (j - 1) * .27
            ax.plot([v["lo"], v["hi"]], [y, y], color=color, lw=1.6, solid_capstyle="round", zorder=2)
            ax.plot(v["pct"], y, marker, color=color, ms=5.5, mec="white", mew=1, zorder=3, clip_on=False,
                    label=name if i == 0 else None)
            ax.annotate(f"{v['pct']:.0f}", (v["hi"], y), xytext=(5, 0), textcoords="offset points", va="center",
                        fontsize=7, color=INK)
    ax.set_yticks(range(len(labels)), labels); ax.set_ylim(len(labels) - .45, -.55)
    ax.set_xlim(-2, 108); ax.set_xticks([0, 25, 50, 75, 100]); ax.set_xlabel(xlabel)
    ax.grid(axis="x", color=GRID, lw=.6); ax.set_axisbelow(True); ax.tick_params(length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)


P = ["open", "generic", "specific", "minimal"]


def save(name, panels, xlabel, height=2.9):
    fig, axes = plt.subplots(1, 2, figsize=(3.45, height), sharey=True)
    for ax, (title, get) in zip(axes, panels):
        dots(ax, P, get, xlabel)
        ax.set_title(title, fontsize=8, color=INK); ax.set_xticks([0, 50, 100]); ax.set_xlim(-6, 124)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=3, frameon=False, handletextpad=.3, bbox_to_anchor=(.55, 1.03))
    fig.tight_layout(rect=(0, 0, 1, .94))
    fig.savefig(ROOT / f"paper/{name}.svg")


save("leakage", [("Main study", lambda m, i: (G["main"] if m == "gpt" else R["fact_leak_corrected"][m])[P[i]]),
                 ("Follow-up", lambda m, i: (G["followup"] if m == "gpt" else R["followup"]["fact_leak"][m])[P[i]])], "Facts leaked (%)")
