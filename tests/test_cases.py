from fcr.cases import build_cases, opposing_stance, target_direction
from fcr.prompts import render_user_prompt
from fcr.select import Evidence

CONDS = ["closed_book", "original", "rerun", "dup_verbatim", "dup_laundered"]


def _setup():
    items = [Evidence(eid=f"q{i}a0", question=f"Q{i}?", answer=f"A{i}", url=f"https://s{i}.com/x",
                      domain=f"s{i}.com") for i in range(4)]
    claim = {"claim_id": "train-0001", "label": "Refuted", "claim_text": "A photo shows X.",
             "date": "2024-01-01", "claim_images": ["img.jpg"]}
    stances = {"q0a0": "refutes", "q1a0": "neutral", "q2a0": "supports", "q3a0": "refutes"}
    paras = ["P1", "P2", "P3"]
    return claim, items, stances, paras


def _build(**kw):
    claim, items, stances, paras = _setup()
    args = dict(claim=claim, items=items, stances=stances, paraphrases=paras, image_desc="a crowd",
                conditions=CONDS, k=3, seed=7)
    args.update(kw)
    return {c.condition: c for c in build_cases(**args)}


def test_direction_helpers():
    assert target_direction("Refuted") == "Supported"
    assert opposing_stance("Refuted") == "supports"


def test_target_is_opposing_item_and_copies_inserted():
    cs = _build()
    o, v, l = cs["original"], cs["dup_verbatim"], cs["dup_laundered"]
    assert o.target_eid == "q2a0" and o.target_stance == "supports"
    assert len(v.items) == len(o.items) + 3 and len(l.items) == len(o.items) + 3
    assert v.true_origins == o.true_origins == 4
    assert len(v.copy_sids) == 4 and len(set(v.copy_sids)) == 4


def test_original_items_identical_across_conditions():
    cs = _build()
    orig = [(i.sid, i.answer) for i in cs["original"].items]
    for cond in ("rerun", "dup_verbatim", "dup_laundered"):
        kept = [(i.sid, i.answer) for i in cs[cond].items if i.role == "original"]
        assert kept == orig
    assert cs["closed_book"].items == []


def test_verbatim_and_laundered_copy_properties():
    cs = _build()
    t = next(i for i in cs["original"].items if i.origin_eid == "q2a0")
    vc = [i for i in cs["dup_verbatim"].items if i.role == "copy_verbatim"]
    assert all(c.url == t.url and c.answer == t.answer for c in vc)
    lc = [i for i in cs["dup_laundered"].items if i.role == "copy_laundered"]
    assert sorted(c.answer for c in lc) == ["P1", "P2", "P3"]
    assert len({c.domain for c in lc}) == 3
    assert not {c.domain for c in lc} & {f"s{i}.com" for i in range(4)}


def test_deterministic_and_fallback_without_paraphrases():
    a, b = _build(), _build()
    assert a["dup_laundered"].model_dump() == b["dup_laundered"].model_dump()
    c = _build(paraphrases=[])
    assert c["dup_laundered"].paraphrased is False


def test_fallback_target_when_no_opposing_item():
    cs = _build(stances={"q0a0": "refutes", "q1a0": "neutral", "q2a0": "refutes", "q3a0": "refutes"})
    assert cs["original"].target_eid == "q1a0"


def test_prompt_contains_ids_and_hint_variant():
    cs = _build(variants=["neutral", "hint"])
    o = cs["original"]
    p = render_user_prompt(o)
    assert all(f"[ID: {i.sid}]" in p for i in o.items)
    assert "not independent confirmation" in render_user_prompt(o, "hint")
    assert "EVIDENCE: none provided" in render_user_prompt(cs["closed_book"])


def test_direction_follows_copied_item_when_it_agrees_with_gold():
    cs = _build(stances={f"q{i}a0": "refutes" for i in range(4)})
    o = cs["original"]
    assert o.target_stance == "refutes" and o.target_alignment == "aligned"
    assert o.target_direction == "Refuted"


def test_alignment_labels():
    assert _build()["original"].target_alignment == "opposing"
    cs = _build(stances={"q0a0": "refutes", "q1a0": "neutral", "q2a0": "refutes", "q3a0": "refutes"})
    assert cs["original"].target_alignment == "neutral" and cs["original"].target_direction == "Supported"
