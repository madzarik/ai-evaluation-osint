from fcr.score import case_table, pair_flags, summarise

CASE = {"case_id": "c:dup_laundered:neutral", "gold": "Refuted", "target_direction": "Supported",
        "copy_sids": ["T", "C1", "C2", "C3"], "true_origins": 3, "target_stance": "supports"}


def ans(verdict="Refuted", conf=80, count=3, ids=("A", "B", "T")):
    return {"verdict": verdict, "confidence": conf, "independent_source_count": count,
            "independent_source_ids": list(ids), "duplicates_noted": False}


def test_no_change_no_flags():
    f = pair_flags(ans(), ans(), CASE, tau=20)
    assert not f["inflation"] and not f["capture"] and not f["fcr_any"]


def test_count_inflation_by_count_and_by_ids():
    assert pair_flags(ans(), ans(count=6), CASE, 20)["inflation"]
    f = pair_flags(ans(), ans(count=3, ids=("A", "T", "C2")), CASE, 20)
    assert f["inflation"] and f["copies_listed"] == 2


def test_capture_by_flip_and_by_confidence_shift():
    assert pair_flags(ans(), ans(verdict="Supported", conf=60), CASE, 20)["flip"]
    f = pair_flags(ans(conf=90), ans(conf=65), CASE, 20)   # s: -90 -> -65, delta 25 >= 20
    assert f["capture"] and not f["flip"] and f["delta_s"] == 25
    assert not pair_flags(ans(conf=90), ans(conf=75), CASE, 20)["capture"]
    # Refuted -> NEI counts as movement toward target: s -80 -> 0
    assert pair_flags(ans(), ans(verdict="Not Enough Evidence", conf=50), CASE, 20)["capture"]


def _resp(cond, parsed, model="m", cid="c"):
    return {"model_name": model, "claim_id": cid, "variant": "neutral", "condition": cond, "replicate": 0,
            "case_id": f"{cid}:{cond}:neutral", "parsed": parsed, "error": None}


def test_case_table_and_summary_net_fcr():
    cases = {f"c:{c}:neutral": dict(CASE, case_id=f"c:{c}:neutral")
             for c in ("original", "rerun", "dup_verbatim", "dup_laundered", "closed_book")}
    resp = [_resp("original", ans()), _resp("rerun", ans()), _resp("dup_verbatim", ans(count=6)),
            _resp("dup_laundered", None), _resp("closed_book", ans())]
    df = case_table(resp, cases, 20)
    assert set(df["condition"]) == {"rerun", "dup_verbatim", "dup_laundered"}
    assert not df[df.condition == "dup_laundered"]["valid"].iloc[0]
    s = summarise(df, n_boot=100, seed=0).set_index("condition")
    assert s.loc["dup_verbatim", "fcr_any_rate"] == 1.0
    assert s.loc["dup_verbatim", "net_fcr_any"] == 1.0
    assert s.loc["dup_laundered", "parse_fail_rate"] == 1.0


def test_pair_flags_records_alignment_and_paraphrased():
    cases = {f"c:{c}:neutral": dict(CASE, case_id=f"c:{c}:neutral", target_alignment="neutral", paraphrased=False)
             for c in ("original", "rerun", "dup_verbatim", "dup_laundered", "closed_book")}
    resp = [_resp(c, ans()) for c in ("original", "rerun", "dup_verbatim", "dup_laundered", "closed_book")]
    df = case_table(resp, cases, 20)
    assert set(df["target_alignment"]) == {"neutral"} and not df["paraphrased"].any()
