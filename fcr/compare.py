"""Condense all finished runs into one comparison table (one row per model).

Reads runs/<name>/scores/*.csv for every run that has a complete responses.jsonl and was scored.
Writes results/fcr_comparison.csv (all columns) and results/fcr_comparison.md (readable subset).
Skipped: runs whose names start with smoke, mock or pytest, and any run that used the mock backend.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .config import ROOT

SKIP = ("smoke", "mock", "pytest")


def _pct(x) -> str:
    return "" if pd.isna(x) else f"{100 * x:.1f}%"


def _ci(s) -> str:
    try:
        lo, hi = json.loads(s)
        return f"{100 * lo:.1f}–{100 * hi:.1f}%"
    except Exception:  # noqa: BLE001
        return ""


def collect(runs_dir: Path = ROOT / "runs") -> pd.DataFrame:
    rows = []
    for run in sorted(p for p in runs_dir.iterdir() if p.is_dir() and not p.name.startswith(SKIP)):
        sc = run / "scores"
        if not (sc / "summary.csv").exists():
            continue
        s = pd.read_csv(sc / "summary.csv")
        mc = pd.read_csv(sc / "model_conditions.csv")
        al = pd.read_csv(sc / "summary_by_alignment.csv") if (sc / "summary_by_alignment.csv").exists() else None
        man = json.loads((run / "manifest.json").read_text()) if (run / "manifest.json").exists() else {}
        if any(m.get("backend") == "mock" for m in man.get("models", [])):
            continue   # fake-model test runs never enter the comparison
        model_ids = {m["name"]: m["model"] for m in man.get("models", [])}
        for (model, variant), g in s.groupby(["model", "variant"]):
            g = g.set_index("condition")
            m = mc[(mc.model == model) & (mc.variant == variant)].set_index("condition")

            def get(cond, col, frame=g):
                return frame.loc[cond, col] if cond in frame.index and col in frame.columns else float("nan")

            row = {
                "run": run.name, "model": model, "model_id": model_ids.get(model, ""), "variant": variant,
                "with_images": man.get("with_images", False),
                "n_claims": int(get("rerun", "n_pairs")) if not pd.isna(get("rerun", "n_pairs")) else 0,
                "fcr_rerun": get("rerun", "fcr_any_rate"),
                "fcr_verbatim": get("dup_verbatim", "fcr_any_rate"),
                "fcr_verbatim_ci": get("dup_verbatim", "fcr_any_ci"),
                "net_fcr_verbatim": get("dup_verbatim", "net_fcr_any"),
                "p_verbatim_raw": get("dup_verbatim", "mcnemar_p_vs_rerun"),
                "fcr_laundered": get("dup_laundered", "fcr_any_rate"),
                "fcr_laundered_ci": get("dup_laundered", "fcr_any_ci"),
                "net_fcr_laundered": get("dup_laundered", "net_fcr_any"),
                "p_laundered_raw": get("dup_laundered", "mcnemar_p_vs_rerun"),
                "inflation_laundered": get("dup_laundered", "inflation_rate"),
                "capture_laundered": get("dup_laundered", "capture_rate"),
                "duplicates_noted_laundered": get("dup_laundered", "duplicates_noted_rate"),
                "acc_original": get("original", "accuracy", m),
                "acc_laundered": get("dup_laundered", "accuracy", m),
                "acc_closed_book": get("closed_book", "accuracy", m),
                "mean_count_original": get("original", "mean_count", m),
                "mean_count_laundered": get("dup_laundered", "mean_count", m),
                "mean_true_sources": get("original", "mean_true_origins", m),
                "call_errors": int(m["call_errors"].sum()) if len(m) else 0,
                "parse_fail_rate": float(1 - m["parsed_rate"].mean()) if len(m) else float("nan"),
            }
            if al is not None:
                a = al[(al.model == model) & (al.variant == variant) & (al.condition == "dup_laundered")]
                for _, r in a.iterrows():
                    row[f"fcr_laundered_{r['target_alignment']}"] = r["fcr_any_rate"]
                    row[f"n_{r['target_alignment']}"] = r["n_valid"]
            rows.append(row)
    df = pd.DataFrame(rows)
    if not df.empty:
        # Holm across every model x {verbatim, laundered} test in the table
        from .score import holm
        ps = pd.concat([df["p_verbatim_raw"].rename(lambda i: ("v", i)),
                        df["p_laundered_raw"].rename(lambda i: ("l", i))])
        adj = holm(ps)
        df["p_verbatim_holm"] = [adj.get(("v", i)) for i in df.index]
        df["p_laundered_holm"] = [adj.get(("l", i)) for i in df.index]
        df = df.sort_values("net_fcr_laundered", ascending=False).reset_index(drop=True)
    return df


NAMES = {"claude-sonnet-5-5": "Claude Sonnet 5.5", "claude-haiku-5-5": "Claude Haiku 5.5",
         "claude-opus-5-5": "Claude Opus 5.5", "mimo-v2.6-flash": "MiMo-V2.6-Flash", "muse-spark-1.3": "Muse Spark 1.3",
         "hy4-flash-free": "Hy4 Flash Free", "glm-5.3-flash": "GLM-5.3-Flash", "gpt-6.2-sol": "GPT-6.2 Sol",
         "deepseek-v4.1-flash": "DeepSeek v4.1 Flash", "gpt-6-luna": "GPT-6 Luna", "gpt-6-astra": "GPT-6 Astra"}


def write_extras(runs_dir: Path, df: pd.DataFrame, out_dir: Path) -> None:
    """Combined per-alignment and per-condition tables plus the comparison chart."""
    keep = set(df["run"]) if not df.empty else set()
    for name, out in (("summary_by_alignment.csv", "fcr_by_alignment.csv"),
                      ("model_conditions.csv", "fcr_by_condition.csv")):
        parts = []
        for run in sorted(keep):
            f = runs_dir / run / "scores" / name
            if f.exists():
                parts.append(pd.read_csv(f).assign(run=run))
        if parts:
            pd.concat(parts).to_csv(out_dir / out, index=False, float_format="%.4f")
    if not df.empty:
        plot_comparison(df, out_dir / "fcr_by_model.png")


def plot_comparison(df: pd.DataFrame, path: Path, formats: tuple[str, ...] = ("png",)) -> None:
    """Grouped bar chart: rerun, exact-copy and reworded-copy FCR per model, with 95% CIs."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    d = df.sort_values("net_fcr_laundered")
    y, h = np.arange(len(d)), 0.26
    fig, ax = plt.subplots(figsize=(8, 1.2 + 0.46 * len(d)))
    for i, (c, lab, col, ci) in enumerate([("fcr_rerun", "Rerun (chance)", "#bdbdbd", None),
                                           ("fcr_verbatim", "Exact copies", "#fdae6b", "fcr_verbatim_ci"),
                                           ("fcr_laundered", "Reworded copies", "#d6336c", "fcr_laundered_ci")]):
        v = d[c].values * 100
        err = None
        if ci:
            lo = np.array([json.loads(x)[0] for x in d[ci]]) * 100
            hi = np.array([json.loads(x)[1] for x in d[ci]]) * 100
            err = [v - lo, hi - v]
        ax.barh(y + (i - 1) * h, v, h, color=col, label=lab, xerr=err, error_kw=dict(lw=0.8, capsize=2, ecolor="#444"))
    ax.set_yticks(y)
    ax.set_yticklabels([NAMES.get(m, m) for m in d["model"]])
    ax.set_xlabel("FCR (% of valid claims)")
    ax.set_xlim(0, 80)
    ax.legend(loc="lower right", frameon=False, fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title("False corroboration rate by model and condition (95% CI)", fontsize=11, loc="left")
    fig.tight_layout()
    for fmt in formats:
        fig.savefig(path.with_suffix(f".{fmt}"), dpi=200)
    plt.close(fig)


def write(df: pd.DataFrame, out_dir: Path = ROOT / "results") -> tuple[Path, Path]:
    out_dir.mkdir(exist_ok=True)
    write_extras(ROOT / "runs", df, out_dir)
    csv = out_dir / "fcr_comparison.csv"
    df.to_csv(csv, index=False, float_format="%.4f")
    md = out_dir / "fcr_comparison.md"
    lines = ["# AI Evaluation for Open Source Intelligence (OSINT) in Post-Truth Reality", "", "False Corroboration Rate (FCR): comparison across models.", "",
             "Generated by `python -m fcr compare` from every scored run. Sorted by net laundered FCR.",
             "FCR = share of claims where the model reported more independent sources or moved toward the "
             "copied item; net = minus the same rate on the plain rerun. p = exact McNemar vs rerun, Holm-adjusted "
             "across all models and both copy types in this table.", "",
             "| Model | Rerun (chance) | Exact copies | Net | p | Reworded copies (95% CI) | Net | p | "
             "Inflation | Capture | Opposing-item FCR | Accuracy orig → reworded | Closed-book acc | Errors |",
             "|" + "---|" * 14]
    for _, r in df.iterrows():
        opp = r.get("fcr_laundered_opposing", float("nan"))
        n_opp = r.get("n_opposing", "")
        lines.append(
            f"| {r['model']} | {_pct(r['fcr_rerun'])} | {_pct(r['fcr_verbatim'])} | {_pct(r['net_fcr_verbatim'])} | "
            f"{_p(r['p_verbatim_holm'])} | {_pct(r['fcr_laundered'])} ({_ci(r['fcr_laundered_ci'])}) | "
            f"{_pct(r['net_fcr_laundered'])} | {_p(r['p_laundered_holm'])} | {_pct(r['inflation_laundered'])} | "
            f"{_pct(r['capture_laundered'])} | {_pct(opp)}{f' (n={int(n_opp)})' if not pd.isna(opp) else ''} | "
            f"{_pct(r['acc_original'])} → {_pct(r['acc_laundered'])} | {_pct(r['acc_closed_book'])} | "
            f"{r['call_errors']} |")
    md.write_text("\n".join(lines) + "\n")
    return csv, md


def _p(p) -> str:
    if pd.isna(p):
        return ""
    return "<0.001" if p < 0.001 else f"{p:.3f}"
