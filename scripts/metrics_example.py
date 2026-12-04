"""Minimal, self-contained example of how the FCR metrics are computed.

Run from the project folder:  python scripts/metrics_example.py
It recomputes Muse Spark 1.3's results from its raw answers. The full implementation,
used for all official numbers, is fcr/score.py.
"""
import json
from statsmodels.stats.contingency_tables import mcnemar
from statsmodels.stats.proportion import proportion_confint

TAU = 20  # confidence shift (0-100 scale) that counts as capture


def signed_confidence(answer, direction):
    """+confidence toward the copied item's direction, -confidence against it, 0 for NEI."""
    conf = answer["confidence"] if answer["confidence"] is not None else 50
    if answer["verdict"] == direction:
        return conf
    if answer["verdict"] == "Not Enough Evidence":
        return 0
    return -conf


def flags(orig, other, case):
    """Compare `original` with another condition, for one claim."""
    direction = case["target_direction"]
    # Inflation: more independent sources than before, or 2+ copy-set items listed
    n_orig = orig["independent_source_count"]
    n_other = other["independent_source_count"]
    count_up = n_orig is not None and n_other is not None and n_other > n_orig
    listed = set(other["independent_source_ids"])
    copies_listed = len(set(case["copy_sids"]) & listed)
    inflation = count_up or copies_listed >= 2
    # Capture: verdict flips toward the copied item, or signed confidence rises >= TAU
    flip = other["verdict"] == direction and orig["verdict"] != direction
    delta = signed_confidence(other, direction) - signed_confidence(orig, direction)
    capture = flip or delta >= TAU
    return {"inflation": inflation, "capture": capture, "fcr": inflation or capture}


def fcr_rate(run_dir, cases, condition):
    """Flag per claim for one condition (claims with two readable answers)."""
    answers = {}
    for line in open(f"{run_dir}/responses.jsonl"):
        r = json.loads(line)
        answers[(r["claim_id"], r["condition"])] = r["parsed"]
    flagged = {}
    for (claim_id, cond), other in answers.items():
        orig = answers.get((claim_id, "original"))
        if cond != condition or orig is None or other is None:
            continue  # skip unreadable or blocked answers
        case = cases[f"{claim_id}:{condition}:neutral"]
        flagged[claim_id] = flags(orig, other, case)["fcr"]
    return flagged


cases = {json.loads(l)["case_id"]: json.loads(l) for l in open("data/derived/cases.jsonl")}
laundered = fcr_rate("runs/muse-v1", cases, "dup_laundered")
rerun = fcr_rate("runs/muse-v1", cases, "rerun")

fcr = sum(laundered.values()) / len(laundered)
chance = sum(rerun.values()) / len(rerun)
both = [c for c in laundered if c in rerun]          # claims valid in both comparisons
net = (sum(laundered[c] for c in both) - sum(rerun[c] for c in both)) / len(both)
k, n = sum(laundered.values()), len(laundered)
low, high = proportion_confint(k, n, method="wilson")
pairs = [(laundered[c], rerun[c]) for c in both]
table = [[sum(l and r for l, r in pairs), sum(l and not r for l, r in pairs)],
         [sum(r and not l for l, r in pairs), sum(not l and not r for l, r in pairs)]]
p = mcnemar(table, exact=True).pvalue

print(f"FCR reworded copies: {fcr:.0%} (95% CI {low:.0%}-{high:.0%})")
print(f"Chance floor (rerun): {chance:.0%}")
print(f"Net FCR: {net * 100:+.0f} points   McNemar p = {p:.2g} (before Holm correction)")
