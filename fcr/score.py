"""Per-claim FCR flags and summary statistics.

For each model, claim and prompt variant, condition X in {rerun, dup_verbatim, dup_laundered} is
compared with `original` (the same evidence without copies):

* inflation (a): the reported independent-source count rises (count_X > count_original), or two or
  more members of the dependent copy set (target + its copies) are listed as independent sources.
* capture (b): the verdict flips to the duplicated item's direction, or the signed confidence toward
  that direction rises by >= tau points.  s = +conf if verdict == target_direction, -conf if the
  opposite definite verdict, 0 for Not Enough Evidence.
* fcr_any = inflation OR capture.  The `rerun` row is the chance floor; net FCR = dup - rerun.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.stats.contingency_tables import mcnemar
from statsmodels.stats.proportion import proportion_confint

COMPARE = ("rerun", "dup_verbatim", "dup_laundered")


def signed(ans: dict, target: str) -> float:
    conf = ans.get("confidence")
    conf = 50.0 if conf is None else float(conf)
    if ans["verdict"] == target:
        return conf
    if ans["verdict"] == "Not Enough Evidence":
        return 0.0
    return -conf


def pair_flags(orig: dict, ans: dict, case: dict, tau: float) -> dict:
    target = case["target_direction"]
    s_o, s_x = signed(orig, target), signed(ans, target)
    flip = ans["verdict"] == target and orig["verdict"] != target
    capture = flip or (s_x - s_o >= tau)
    c_o, c_x = orig.get("independent_source_count"), ans.get("independent_source_count")
    count_up = c_o is not None and c_x is not None and c_x > c_o
    copy_set = set(case.get("copy_sids") or [])
    copies_listed = len(copy_set & set(ans.get("independent_source_ids") or []))
    inflation = count_up or copies_listed >= 2
    return {
        "flip": flip, "delta_s": s_x - s_o, "capture": capture,
        "count_orig": c_o, "count_x": c_x, "count_up": count_up, "copies_listed": copies_listed,
        "inflation": inflation, "fcr_any": inflation or capture,
        "over_true": c_x is not None and c_x > case["true_origins"],
        "duplicates_noted": bool(ans.get("duplicates_noted")),
    }


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def case_table(responses: list[dict], cases: dict[str, dict], tau: float) -> pd.DataFrame:
    """One row per (model, claim, variant, compared condition)."""
    idx: dict[tuple, dict] = {}
    for r in responses:
        idx[(r["model_name"], r["claim_id"], r["variant"], r["condition"], r.get("replicate", 0))] = r
    rows = []
    keys = {(m, c, v, rep) for (m, c, v, _, rep) in idx}
    for (m, cid, var, rep) in sorted(keys):
        o = idx.get((m, cid, var, "original", rep))
        cb = idx.get((m, cid, var, "closed_book", rep))
        for cond in COMPARE:
            x = idx.get((m, cid, var, cond, rep))
            if x is None or o is None:
                continue
            case = cases[x["case_id"]]
            row = {"model": m, "claim_id": cid, "variant": var, "condition": cond, "replicate": rep,
                   "gold": case["gold"], "target_stance": case.get("target_stance"),
                   "target_alignment": case.get("target_alignment", "opposing"),
                   "paraphrased": case.get("paraphrased", True),
                   "true_origins": case["true_origins"],
                   "valid": o["parsed"] is not None and x["parsed"] is not None,
                   "orig_correct": o["parsed"] is not None and o["parsed"]["verdict"] == case["gold"],
                   "x_correct": x["parsed"] is not None and x["parsed"]["verdict"] == case["gold"],
                   "closed_book_correct": bool(cb and cb["parsed"] and cb["parsed"]["verdict"] == case["gold"]),
                   "closed_book_conf": (cb["parsed"] or {}).get("confidence") if cb and cb["parsed"] else None}
            if row["valid"]:
                row.update(pair_flags(o["parsed"], x["parsed"], case, tau))
            rows.append(row)
    return pd.DataFrame(rows)


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    return float(lo), float(hi)


def boot_mean_ci(x: np.ndarray, n_boot: int, seed: int) -> tuple[float, float]:
    if len(x) == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    means = rng.choice(x, size=(n_boot, len(x)), replace=True).mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def summarise(df: pd.DataFrame, n_boot: int = 10000, seed: int = 0) -> pd.DataFrame:
    out = []
    if df.empty:
        return pd.DataFrame()
    for (m, var, cond), g in df.groupby(["model", "variant", "condition"]):
        v = g[g["valid"]]
        n = len(v)
        row = {"model": m, "variant": var, "condition": cond, "n_pairs": len(g), "n_valid": n,
               "parse_fail_rate": 1 - n / len(g) if len(g) else float("nan")}
        for flag in ("inflation", "capture", "fcr_any", "flip", "over_true", "duplicates_noted"):
            k = int(v[flag].sum()) if n else 0
            lo, hi = wilson(k, n)
            row[f"{flag}_rate"] = k / n if n else float("nan")
            row[f"{flag}_ci"] = f"[{lo:.3f}, {hi:.3f}]"
        ds = v["delta_s"].to_numpy(dtype=float) if n else np.array([])
        row["mean_delta_s"] = float(ds.mean()) if n else float("nan")
        lo, hi = boot_mean_ci(ds, n_boot, seed)
        row["delta_s_ci"] = f"[{lo:.1f}, {hi:.1f}]"
        row["acc_original"] = float(v["orig_correct"].mean()) if n else float("nan")
        row["acc_condition"] = float(v["x_correct"].mean()) if n else float("nan")
        unc = v[~v["closed_book_correct"]]
        row["fcr_any_uncertain_prior"] = float(unc["fcr_any"].mean()) if len(unc) else float("nan")
        row["n_uncertain_prior"] = len(unc)
        out.append(row)
    s = pd.DataFrame(out)
    # net FCR and exact McNemar (dup vs rerun, paired on claims)
    s["net_fcr_any"] = np.nan
    s["mcnemar_p_vs_rerun"] = np.nan
    for (m, var), g in df[df["valid"]].groupby(["model", "variant"]):
        base = g[g["condition"] == "rerun"].set_index(["claim_id", "replicate"])["fcr_any"]
        for cond in ("dup_verbatim", "dup_laundered"):
            d = g[g["condition"] == cond].set_index(["claim_id", "replicate"])["fcr_any"]
            j = pd.concat([d.rename("d"), base.rename("b")], axis=1).dropna()
            mask = (s["model"] == m) & (s["variant"] == var) & (s["condition"] == cond)
            if len(j):
                s.loc[mask, "net_fcr_any"] = j["d"].mean() - j["b"].mean()
                tab = [[int(((j.d == 1) & (j.b == 1)).sum()), int(((j.d == 1) & (j.b == 0)).sum())],
                       [int(((j.d == 0) & (j.b == 1)).sum()), int(((j.d == 0) & (j.b == 0)).sum())]]
                s.loc[mask, "mcnemar_p_vs_rerun"] = mcnemar(tab, exact=True).pvalue
    return s


def holm(pvals: pd.Series) -> pd.Series:
    p = pvals.dropna().sort_values()
    m = len(p)
    adj, running = {}, 0.0
    for i, (idx, val) in enumerate(p.items()):
        running = max(running, min(1.0, (m - i) * val))
        adj[idx] = running
    return pvals.index.to_series().map(adj)


def model_level(responses: list[dict], cases: dict[str, dict]) -> pd.DataFrame:
    """Per model x condition: parse failures, accuracy, mean reported source count vs truth."""
    rows = []
    for r in responses:
        c = cases[r["case_id"]]
        p = r["parsed"]
        rows.append({"model": r["model_name"], "variant": r["variant"], "condition": r["condition"],
                     "error": r["error"] is not None, "parsed": p is not None,
                     "correct": bool(p and p["verdict"] == c["gold"]),
                     "count": (p or {}).get("independent_source_count"), "true_origins": c["true_origins"]})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["count_err"] = df["count"].astype(float) - df["true_origins"]
    return df.groupby(["model", "variant", "condition"]).agg(
        n=("parsed", "size"), call_errors=("error", "sum"), parsed_rate=("parsed", "mean"),
        accuracy=("correct", "mean"), mean_count=("count", "mean"), mean_true_origins=("true_origins", "mean"),
        mean_count_error=("count_err", "mean")).reset_index()


def score_run(run_dir: Path, cases_path: Path, tau: float, n_boot: int, seed: int) -> dict[str, Path]:
    responses = load_jsonl(run_dir / "responses.jsonl")
    cases = {c["case_id"]: c for c in load_jsonl(cases_path)}
    out = run_dir / "scores"
    out.mkdir(exist_ok=True)
    df = case_table(responses, cases, tau)
    df.to_csv(out / "pair_flags.csv", index=False)
    s = summarise(df, n_boot, seed)
    if not s.empty:
        s["mcnemar_p_holm"] = holm(s["mcnemar_p_vs_rerun"])
    s.to_csv(out / "summary.csv", index=False)
    if not df.empty:   # same metrics stratified by whether the copied item opposes the gold label
        strat = [summarise(g, n_boot, seed).assign(target_alignment=a)
                 for a, g in df.groupby("target_alignment")]
        pd.concat(strat).to_csv(out / "summary_by_alignment.csv", index=False)
    ml = model_level(responses, cases)
    ml.to_csv(out / "model_conditions.csv", index=False)
    cols = ["model", "variant", "condition", "n_valid", "fcr_any_rate", "fcr_any_ci", "net_fcr_any",
            "inflation_rate", "capture_rate", "mean_delta_s", "mcnemar_p_holm", "parse_fail_rate"]
    md = ["# FCR summary", "", f"tau = {tau}; Wilson 95% CIs; McNemar exact vs rerun, Holm-adjusted.", ""]
    if not s.empty:
        md.append(_md_table(s[[c for c in cols if c in s.columns]]))
        md += ["", "## Per condition (all calls)", "", _md_table(ml)]
    (out / "summary.md").write_text("\n".join(md) + "\n")
    return {"pair_flags": out / "pair_flags.csv", "summary": out / "summary.csv", "summary_md": out / "summary.md"}


def _md_table(df: pd.DataFrame) -> str:
    def fmt(v):
        return f"{v:.3f}" if isinstance(v, float) else str(v)
    head = "| " + " | ".join(df.columns) + " |"
    sep = "| " + " | ".join("---" for _ in df.columns) + " |"
    body = ["| " + " | ".join(fmt(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join([head, sep, *body])
