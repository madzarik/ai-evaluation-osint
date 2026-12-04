"""Source contamination maps.

Per claim: a graph whose nodes are the evidence items shown to the model, grouped by source domain.
Copies point to the item they were derived from (dashed edge). A thick outline marks items the model
listed as independent sources, so false corroboration is visible as several outlined nodes inside one
dependency cluster. Also writes an all-claims GraphML file and a model x condition FCR chart.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402
import pandas as pd  # noqa: E402

ROLE_COLOR = {"original": "#8da0cb", "target": "#d95f02", "copy_verbatim": "#fc8d62", "copy_laundered": "#e7298a"}


def claim_graph(case: dict, answer: dict | None) -> nx.DiGraph:
    g = nx.DiGraph(claim_id=case["claim_id"], condition=case["condition"])
    counted = set((answer or {}).get("independent_source_ids") or [])
    target_sid = (case.get("copy_sids") or [None])[0]
    by_origin = {}
    for it in case["items"]:
        role = "target" if it["sid"] == target_sid else it["role"]
        g.add_node(it["sid"], domain=it["domain"], role=role, counted=it["sid"] in counted,
                   origin=it["origin_eid"])
        if it["role"] == "original":
            by_origin[it["origin_eid"]] = it["sid"]
    for it in case["items"]:
        if it["role"] != "original":
            g.add_edge(it["sid"], by_origin[it["origin_eid"]], kind="copied_from")
    # same-domain original items are also dependent
    doms: dict[str, list[str]] = {}
    for it in case["items"]:
        if it["role"] == "original":
            doms.setdefault(it["domain"], []).append(it["sid"])
    for sids in doms.values():
        for a, b in zip(sids, sids[1:]):
            g.add_edge(a, b, kind="same_domain")
    return g


def draw_claim_on(ax, g: nx.DiGraph, title: str) -> None:
    """Draw one contamination map on an existing matplotlib axis."""
    pos = nx.spring_layout(g.to_undirected(), seed=1, k=1.2)
    colors = [ROLE_COLOR.get(g.nodes[n]["role"], "#999") for n in g]
    widths = [3.5 if g.nodes[n]["counted"] else 0.5 for n in g]
    nx.draw_networkx_nodes(g, pos, node_color=colors, edgecolors="black", linewidths=widths, node_size=900, ax=ax)
    nx.draw_networkx_labels(g, pos, labels={n: n for n in g}, font_size=7, font_weight="bold", ax=ax)
    below = {n: (x, y - 0.19) for n, (x, y) in pos.items()}
    nx.draw_networkx_labels(g, below, labels={n: g.nodes[n]["domain"][:24] for n in g}, font_size=7,
                            font_color="#333", ax=ax)
    for kind, style in (("copied_from", "dashed"), ("same_domain", "dotted")):
        es = [(u, v) for u, v, d in g.edges(data=True) if d["kind"] == kind]
        nx.draw_networkx_edges(g, pos, edgelist=es, style=style, arrows=kind == "copied_from", ax=ax)
    handles = [plt.Line2D([], [], marker="o", ls="", color=c, label=r) for r, c in ROLE_COLOR.items()]
    handles.append(plt.Line2D([], [], marker="o", ls="", mfc="white", mec="black", mew=3, label="counted independent"))
    ax.legend(handles=handles, fontsize=7, loc="lower left")
    ax.margins(0.18)
    ax.set_title(title, fontsize=9)
    ax.axis("off")


def draw_claim(g: nx.DiGraph, title: str, path: Path, formats: tuple[str, ...] = ("png",)) -> None:
    fig, ax = plt.subplots(figsize=(7, 5))
    draw_claim_on(ax, g, title)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    for fmt in formats:
        fig.savefig(path.with_suffix(f".{fmt}"), dpi=200)
    plt.close(fig)


def fcr_chart(summary: pd.DataFrame, path: Path) -> None:
    s = summary[summary["condition"].isin(["rerun", "dup_verbatim", "dup_laundered"])]
    if s.empty:
        return
    piv = s.pivot_table(index="model", columns="condition", values="fcr_any_rate")
    ax = piv.plot.bar(figsize=(max(6, len(piv) * 1.2), 4), rot=30)
    ax.set_ylabel("FCR (any)")
    ax.set_ylim(0, 1)
    ax.set_title("False corroboration rate by model and condition (rerun = chance floor)")
    plt.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(path, dpi=150)
    plt.close()


def make_maps(run_dir: Path, cases_path: Path, n_examples: int = 10) -> Path:
    from .score import load_jsonl
    cases = {c["case_id"]: c for c in load_jsonl(cases_path)}
    resp = load_jsonl(run_dir / "responses.jsonl")
    out = run_dir / "maps"
    flags_path = run_dir / "scores" / "pair_flags.csv"
    flags = pd.read_csv(flags_path) if flags_path.exists() else pd.DataFrame()
    all_g = nx.DiGraph()
    examples: dict[str, list] = {}
    for r in resp:
        if r["condition"] not in ("dup_verbatim", "dup_laundered"):
            continue
        case = cases[r["case_id"]]
        g = claim_graph(case, r["parsed"])
        prefix = f"{r['model_name']}|{r['case_id']}|"
        all_g.update(nx.relabel_nodes(g, {n: prefix + n for n in g}))
        examples.setdefault(r["model_name"], []).append((r, g))
    for model, items in examples.items():
        # show flagged (falsely corroborated) cases first
        if not flags.empty:
            bad = set(flags[(flags["model"] == model) & (flags.get("fcr_any") == True)]["claim_id"])  # noqa: E712
            items.sort(key=lambda x: x[0]["claim_id"] not in bad)
        for r, g in items[:n_examples]:
            p = r["parsed"] or {}
            title = (f"{model} | {r['claim_id']} | {r['condition']} | verdict={p.get('verdict')} "
                     f"conf={p.get('confidence')} count={p.get('independent_source_count')} "
                     f"(true={cases[r['case_id']]['true_origins']})")
            safe = model.replace("/", "_")
            draw_claim(g, title, out / safe / f"{r['claim_id']}_{r['condition']}.png")
    nx.write_graphml(all_g, out / "contamination_all.graphml")
    summ = run_dir / "scores" / "summary.csv"
    if summ.exists():
        fcr_chart(pd.read_csv(summ), out / "fcr_by_model.png")
    (out / "README.txt").write_text(json.dumps({
        "legend": {"orange-red": "target item (opposes gold label)", "light orange": "verbatim copy",
                   "pink": "laundered copy (fictional domain)", "blue": "other original evidence",
                   "thick outline": "model listed it as an independent source",
                   "dashed arrow": "copied from", "dotted": "same source domain"}}, indent=2))
    return out
