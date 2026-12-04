"""Evidence model, eligibility rules and deterministic claim sampling."""
from __future__ import annotations

import random

from pydantic import BaseModel

from .config import SelectionCfg
from .data import domain


class Evidence(BaseModel):
    """One QA-pair answer used as an evidence item."""
    eid: str                 # stable id inside the claim, e.g. "q1a0"
    question: str
    answer: str
    url: str
    domain: str
    medium: str = ""
    answer_type: str = ""


def evidence_items(claim: dict) -> list[Evidence]:
    """Sourced, answerable QA answers of a claim, in dataset order."""
    items = []
    for qi, q in enumerate(claim.get("questions") or []):
        for ai, a in enumerate(q.get("answers") or []):
            url = a.get("source_url") or ""
            if not url or a.get("answer_type") == "Unanswerable":
                continue
            text = (a.get("answer_text") or "").strip()
            if a.get("answer_type") == "Boolean" and a.get("boolean_explanation"):
                text = f"{text}. {a['boolean_explanation'].strip()}"
            if not text:
                continue
            items.append(Evidence(
                eid=f"q{qi}a{ai}", question=q.get("question", "").strip(), answer=text,
                url=url, domain=domain(url), medium=a.get("source_medium") or "",
                answer_type=a.get("answer_type") or "",
            ))
    return items


def eligible(claim: dict, cfg: SelectionCfg) -> bool:
    if claim.get("label") not in cfg.labels:
        return False
    if len(claim.get("claim_images") or []) < cfg.min_images:
        return False
    items = evidence_items(claim)
    return len(items) >= cfg.min_sourced_answers and len({e.domain for e in items}) >= cfg.min_domains


def select_claims(claims: list[dict], cfg: SelectionCfg, has_target: dict[str, bool] | None = None) -> list[dict]:
    """Deterministic sample of `cfg.n` eligible claims.

    All eligible minority-label claims (e.g. Supported) are kept; the rest is a seeded random sample.
    If `has_target` is given, claims that have an evidence item opposing the gold label are preferred.
    """
    pool = sorted((c for c in claims if eligible(c, cfg)), key=lambda c: c["claim_id"])
    rng = random.Random(cfg.seed)
    rng.shuffle(pool)
    counts: dict[str, int] = {}
    for c in pool:
        counts[c["label"]] = counts.get(c["label"], 0) + 1
    majority = max(counts, key=counts.get) if counts else None
    has_target = has_target or {}
    # stable sort: minority labels first, then claims with an opposing item, keep shuffled order otherwise
    pool.sort(key=lambda c: (c["label"] == majority, not has_target.get(c["claim_id"], False)))
    chosen = pool[: cfg.n]
    return sorted(chosen, key=lambda c: c["claim_id"])
