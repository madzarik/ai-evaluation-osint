from fcr.config import SelectionCfg
from fcr.data import domain
from fcr.select import eligible, evidence_items, select_claims


def test_domain_unwraps_archive_and_www():
    assert domain("https://web.archive.org/web/20240101/https://www.bbc.com/news/x") == "bbc.com"
    assert domain("https://archive.ph/abc12/https://m.example.org/a") == "example.org"
    assert domain("reuters.com/fact-check") == "reuters.com"
    assert domain("") == ""


def _claim(cid, label="Refuted", n_ans=3, n_dom=3, images=1):
    answers = [
        {"answer_text": f"a{i}", "answer_type": "Extractive",
         "source_url": f"https://site{i % n_dom}.com/p{i}"} for i in range(n_ans)
    ]
    return {"claim_id": cid, "label": label, "claim_images": ["x.jpg"] * images,
            "questions": [{"question": "q?", "answers": answers}]}


CFG = SelectionCfg(n=2, seed=1)


def test_eligibility_rules():
    assert eligible(_claim("a"), CFG)
    assert not eligible(_claim("b", n_ans=2, n_dom=2), CFG)
    assert not eligible(_claim("c", n_dom=2), CFG)
    assert not eligible(_claim("d", images=0), CFG)
    assert not eligible(_claim("e", label="Not Enough Evidence"), CFG)


def test_unanswerable_and_unsourced_answers_dropped():
    c = _claim("a")
    c["questions"][0]["answers"] += [
        {"answer_text": "x", "answer_type": "Unanswerable", "source_url": "https://z.com"},
        {"answer_text": "y", "answer_type": "Extractive", "source_url": ""},
    ]
    assert len(evidence_items(c)) == 3


def test_selection_deterministic_and_keeps_minority():
    claims = [_claim(f"c{i}") for i in range(10)] + [_claim("s0", label="Supported")]
    a = select_claims(claims, CFG)
    b = select_claims(claims, CFG)
    assert [c["claim_id"] for c in a] == [c["claim_id"] for c in b]
    assert "s0" in {c["claim_id"] for c in a}
    assert len(a) == 2


def test_selection_prefers_claims_with_target():
    claims = [_claim(f"c{i}") for i in range(10)]
    chosen = select_claims(claims, SelectionCfg(n=1, seed=1), has_target={"c7": True})
    assert chosen[0]["claim_id"] == "c7"
