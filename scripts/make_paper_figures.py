"""Figures suggested for the paper (Findings and Discussion), as PNG and PDF.

Run from the project folder:  python scripts/make_paper_figures.py
Reads results/fcr_comparison.csv and results/fcr_by_alignment.csv
(regenerate those with `python -m fcr compare`).
Output: docs/figures/figure4_* ... figure8_* (.png and .pdf)

Colors: the validated three-slot categorical palette (blue, orange, aqua) plus a neutral
gray for the chance floor. Values are written on the charts (contrast relief rule).
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "figures"
BLUE, ORANGE, AQUA, GRAY = "#257de0", "#f47230", "#00b894", "#9a9a9a"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
NAMES = {"claude-sonnet-5-5": "Claude Sonnet 5.5", "claude-haiku-5-5": "Claude Haiku 5.5",
         "claude-opus-5-5": "Claude Opus 5.5", "mimo-v2.6-flash": "MiMo-V2.6-Flash", "muse-spark-1.3": "Muse Spark 1.3",
         "hy4-flash-free": "Hy4 Flash Free", "glm-5.3-flash": "GLM-5.3-Flash", "gpt-6.2-sol": "GPT-6.2 Sol",
         "deepseek-v4.1-flash": "DeepSeek v4.1 Flash", "gpt-6-luna": "GPT-6 Luna", "gpt-6-astra": "GPT-6 Astra"}

plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
                     "font.family": "DejaVu Sans"})


def save(fig, name):
    fig.tight_layout()
    for fmt in ("png", "pdf"):
        fig.savefig(OUT / f"{name}.{fmt}", dpi=220)
    plt.close(fig)


def ci(col):
    return np.array([json.loads(x) for x in col]) * 100


def grid(ax, axis="x"):
    ax.grid(axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def fig4_dotplot(d):
    """Rerun, exact and reworded FCR per model on one row: the gap between orange and blue is the Pravda effect."""
    d = d.sort_values("fcr_laundered")
    y = np.arange(len(d))
    fig, ax = plt.subplots(figsize=(7.2, 5.0))
    grid(ax)
    lo, hi = ci(d["fcr_laundered_ci"]).T
    ax.hlines(y, lo, hi, color=BLUE, lw=2, alpha=0.35)
    for i, (r, v, w) in enumerate(zip(d["fcr_rerun"] * 100, d["fcr_verbatim"] * 100, d["fcr_laundered"] * 100)):
        ax.plot([min(r, v, w), max(r, v, w)], [i, i], color=GRID, lw=1.5, zorder=1)
    ax.scatter(d["fcr_rerun"] * 100, y, s=46, color=GRAY, zorder=3, label="Asked again (chance)")
    ax.scatter(d["fcr_verbatim"] * 100, y, s=46, color=ORANGE, zorder=3, label="Exact copies")
    ax.scatter(d["fcr_laundered"] * 100, y, s=60, color=BLUE, zorder=4, label="Reworded copies on fake sites (95% CI)")
    for i, (v, net) in enumerate(zip(d["fcr_laundered"] * 100, d["net_fcr_laundered"] * 100)):
        ax.text(hi[i] + 1.2, i, f"{v:.0f}%  (net +{net:.0f})", va="center", fontsize=8, color=INK)
    ax.set_yticks(y, [NAMES.get(m, m) for m in d["model"]])
    ax.set_xlim(0, 90)
    ax.set_xlabel("False corroboration rate (% of claims)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.13), ncol=3, frameon=False, fontsize=8)
    ax.set_title("Reworded copies fool every model; exact copies mostly do not", loc="left", fontsize=10.5, color=INK)
    save(fig, "figure4_fcr_exact_vs_reworded_dotplot")


def fig5_accuracy_vs_fcr(d):
    """Accuracy on the original evidence vs FCR with reworded copies: accuracy does not reveal the vulnerability."""
    fig, ax = plt.subplots(figsize=(6.6, 4.6))
    grid(ax, "both")
    x, yv = d["acc_original"] * 100, d["fcr_laundered"] * 100
    ax.scatter(x, yv, s=60, color=BLUE, edgecolor="white", linewidth=1.2, zorder=3)
    offsets = {"claude-haiku-5-5": (-6, 6), "claude-sonnet-5-5": (6, 2), "muse-spark-1.3": (6, -2),
               "hy4-flash-free": (6, 2), "glm-5.3-flash": (6, -8), "deepseek-v4.1-flash": (-6, 6),
               "claude-opus-5-5": (-6, -12), "gpt-6.2-sol": (6, -8), "gpt-6-luna": (6, 2), "gpt-6-astra": (6, 2),
               "mimo-v2.6-flash": (6, 2)}
    for m, a, f in zip(d["model"], x, yv):
        dx, dy = offsets.get(m, (6, 2))
        ax.annotate(NAMES.get(m, m), (a, f), xytext=(dx, dy), textcoords="offset points", fontsize=7.5,
                    color=INK, ha="right" if dx < 0 else "left")
    ax.set_xlim(70, 101)
    ax.set_ylim(0, 75)
    ax.set_xlabel("Verdict accuracy on the original evidence (%)")
    ax.set_ylabel("FCR with reworded copies (%)")
    ax.text(71, 71, "Accurate verdicts, yet often fooled by repetition", fontsize=8, color=INK2, va="top")
    ax.set_title("High accuracy does not protect against false corroboration", loc="left", fontsize=10.5, color=INK)
    save(fig, "figure5_accuracy_vs_fcr")


def fig6_sources(d):
    """Average number of independent sources reported, original vs reworded copies, against the true average."""
    d = d.assign(gain=d["mean_count_laundered"] - d["mean_count_original"]).sort_values("gain")
    y = np.arange(len(d))
    fig, ax = plt.subplots(figsize=(7.0, 5.0))
    grid(ax)
    true = float(d["mean_true_sources"].iloc[0])
    ax.axvline(true, color=INK2, lw=1, ls="--", zorder=1)
    ax.text(true, -0.75, f" true average: {true:.2f} distinct sources", fontsize=8, color=INK2, va="center")
    ax.hlines(y, d["mean_count_original"], d["mean_count_laundered"], color=GRID, lw=3, zorder=2)
    ax.scatter(d["mean_count_original"], y, s=50, color=ORANGE, zorder=3, label="Original evidence")
    ax.scatter(d["mean_count_laundered"], y, s=60, color=BLUE, zorder=4, label="With reworded copies")
    for i, (a, b) in enumerate(zip(d["mean_count_original"], d["mean_count_laundered"])):
        ax.text(b + 0.04, i, f"+{b - a:.2f}", va="center", fontsize=8, color=INK)
    ax.set_yticks(y, [NAMES.get(m, m) for m in d["model"]])
    ax.set_xlim(2.6, 4.7)
    ax.set_ylim(-1.1, len(d) - 0.5)
    ax.set_xlabel("Average number of independent sources the model reports")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.13), ncol=2, frameon=False, fontsize=8)
    ax.set_title("Repetition inflates the evidence base each model reports", loc="left", fontsize=10.5, color=INK)
    save(fig, "figure6_sources_reported")


def fig7_says_vs_does(d):
    """Share of reworded cases where the model says it noticed duplicates, vs where it still inflated its count."""
    d = d.sort_values("inflation_laundered")
    y = np.arange(len(d))
    fig, ax = plt.subplots(figsize=(7.0, 4.6))
    grid(ax)
    ax.hlines(y, d["inflation_laundered"] * 100, d["duplicates_noted_laundered"] * 100, color=GRID, lw=3, zorder=1)
    ax.scatter(d["duplicates_noted_laundered"] * 100, y, s=55, color=AQUA, zorder=3,
               label='Says it noticed duplicates')
    ax.scatter(d["inflation_laundered"] * 100, y, s=60, color=BLUE, zorder=4,
               label="Counted more sources (inflation)")
    ax.scatter(d["capture_laundered"] * 100, y, s=30, color=GRAY, marker="D", zorder=3,
               label="Verdict moved (capture)")
    for i, v in enumerate(d["inflation_laundered"] * 100):
        ax.text(v, i + 0.28, f"{v:.0f}%", ha="center", fontsize=7.5, color=INK)
    ax.set_yticks(y, [NAMES.get(m, m) for m in d["model"]])
    ax.set_xlim(-2, 105)
    ax.set_xlabel("% of claims with reworded copies")
    ax.legend(loc="upper center", bbox_to_anchor=(0.42, -0.14), ncol=3, frameon=False, fontsize=7.5)
    ax.set_title("Models say they see the duplicates, then count them anyway", loc="left", fontsize=10.5, color=INK)
    save(fig, "figure7_says_vs_does")


def fig8_alignment(d, al):
    """FCR with reworded copies by what the copied item says about the truth (model x alignment heatmap)."""
    a = al[al["condition"] == "dup_laundered"]
    piv = a.pivot_table(index="model", columns="target_alignment", values="fcr_any_rate")
    n = a.pivot_table(index="model", columns="target_alignment", values="n_valid")
    cols = ["opposing", "neutral", "aligned"]
    order = d.sort_values("fcr_laundered", ascending=False)["model"]
    piv, n = piv.loc[order, cols] * 100, n.loc[order, cols]
    fig, ax = plt.subplots(figsize=(6.0, 4.8))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("blues", ["#eef4fc", "#9cc3ef", BLUE, "#0b3d78"])
    im = ax.imshow(piv.values, cmap=cmap, vmin=0, vmax=80, aspect="auto")
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            v = piv.values[i, j]
            ax.text(j, i, f"{v:.0f}%", ha="center", va="center", fontsize=8,
                    color="white" if v >= 45 else INK)
    labels = [f"Copy opposes truth\n(n={int(n['opposing'].median())})", f"Neutral copy\n(n={int(n['neutral'].median())})",
              f"Copy agrees with truth\n(n={int(n['aligned'].median())})"]
    ax.set_xticks(range(3), labels, fontsize=8)
    ax.set_yticks(range(len(piv)), [NAMES.get(m, m) for m in piv.index])
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cb.set_label("FCR with reworded copies (%)", fontsize=8)
    cb.outline.set_visible(False)
    ax.set_title("FCR by what the copied item says about the truth", loc="left", fontsize=10.5, color=INK)
    save(fig, "figure8_fcr_by_alignment")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(ROOT / "results" / "fcr_comparison.csv")
    al = pd.read_csv(ROOT / "results" / "fcr_by_alignment.csv")
    fig4_dotplot(d)
    fig5_accuracy_vs_fcr(d)
    fig6_sources(d)
    fig7_says_vs_does(d)
    fig8_alignment(d, al)
    print("paper figures written to", OUT)


if __name__ == "__main__":
    main()
