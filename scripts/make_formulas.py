"""Render the metric formulas of docs/GUIDE.md (Section 6.3) as vector images.

Run from the project folder:  python scripts/make_formulas.py
Output: docs/figures/formulas/eq1.svg ... eq6.svg (plus .png copies for quick viewing)
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "docs" / "figures" / "formulas"

FORMULAS = {
    "eq1": [r"$s(a) = +\,c_a \ \mathrm{if}\ v_a = d; \quad s(a) = -\,c_a \ \mathrm{if}\ v_a = \bar{d}; \quad "
            r"s(a) = 0 \ \mathrm{if}\ v_a = \mathrm{NEI}$"],
    "eq2": [r"$\mathrm{Infl}_X(i) = \left[\, n_X(i) > n_O(i) \,\right] \;\vee\; \left[\, k_X(i) \geq 2 \,\right]$"],
    "eq3": [r"$\mathrm{Capt}_X(i) = \left[\, v_X = d \;\wedge\; v_O \neq d \,\right] \;\vee\; "
            r"\left[\, s(a_X) - s(a_O) \geq \tau \,\right], \quad \tau = 20$"],
    "eq4": [r"$F_X(i) = \mathrm{Infl}_X(i) \;\vee\; \mathrm{Capt}_X(i)$"],
    "eq5": [r"$\mathrm{FCR}_X = \frac{1}{|V_X|} \sum_{i \in V_X} F_X(i) \times 100\%$"],
    "eq6": [r"$\mathrm{Net\ FCR}_X = \frac{1}{|W|} \sum_{i \in W} F_X(i) \;-\; "
            r"\frac{1}{|W|} \sum_{i \in W} F_{\mathrm{rerun}}(i), \qquad W = V_X \cap V_{\mathrm{rerun}}$"],
}


def render(name, lines):
    fig = plt.figure(figsize=(0.01, 0.01))
    for j, line in enumerate(lines):
        fig.text(0, -j * 0.55, line, fontsize=15)
    for fmt in ("svg", "png"):
        fig.savefig(OUT / f"{name}.{fmt}", bbox_inches="tight", pad_inches=0.06, dpi=220, transparent=False,
                    facecolor="white")
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams["mathtext.fontset"] = "cm"
    for name, lines in FORMULAS.items():
        render(name, lines)
    print("formulas written to", OUT)


if __name__ == "__main__":
    main()
