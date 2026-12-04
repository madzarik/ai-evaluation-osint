"""Regenerate the figures used in docs/GUIDE.md, as PNG (for screens) and PDF (vector, for the paper).

Run from the project folder:  python scripts/make_figures.py
Output: docs/figures/figure1_*, figure2_*, figure3_* (.png and .pdf)
"""
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fcr.compare import collect, plot_comparison  # noqa: E402
from fcr.maps import claim_graph, draw_claim, draw_claim_on  # noqa: E402

OUT = ROOT / "docs" / "figures"
CLAIM = "train-0015"


def load(run):
    rows = (json.loads(line) for line in open(ROOT / "runs" / run / "responses.jsonl"))
    return {(r["claim_id"], r["condition"]): r for r in rows}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cases = {json.loads(line)["case_id"]: json.loads(line) for line in open(ROOT / "data/derived/cases.jsonl")}

    # Figure 1: Muse Spark 1.3, reworded copies (the worked example)
    r = load("muse-v1")[(CLAIM, "dup_laundered")]
    draw_claim(claim_graph(cases[r["case_id"]], r["parsed"]),
               "Muse Spark 1.3 | train-0015 | reworded copies | counted 3 sources (original answer: 2)",
               OUT / "figure1_muse_train-0015_reworded.png", formats=("png", "pdf"))

    # Figure 2: Claude Opus 5.5, exact copies (left) vs reworded copies (right)
    opus = load("opus-v1")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.4))
    for ax, cond, title in zip(axes, ("dup_verbatim", "dup_laundered"),
                               ("Opus 5.5 | exact copies | 2 sources counted (not flagged)",
                                "Opus 5.5 | reworded copies | 3 sources counted (flagged)")):
        r = opus[(CLAIM, cond)]
        draw_claim_on(ax, claim_graph(cases[r["case_id"]], r["parsed"]), title)
    legend = axes[0].get_legend()
    handles, labels = legend.legend_handles, [t.get_text() for t in legend.get_texts()]
    for ax in axes:                      # one shared legend below both panels
        ax.get_legend().remove()
    fig.legend(handles, labels, loc="lower center", ncol=5, fontsize=8, frameon=False)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    for fmt in ("png", "pdf"):
        fig.savefig(OUT / f"figure2_opus_train-0015_exact_vs_reworded.{fmt}", dpi=200)
    plt.close(fig)

    # Figure 3: FCR by model and condition, all scored runs
    plot_comparison(collect(), OUT / "figure3_fcr_by_model.png", formats=("png", "pdf"))
    print("figures written to", OUT)


if __name__ == "__main__":
    main()
