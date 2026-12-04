"""Build the paired test cases (claim x condition) from a selected claim.

Pairing rule: every condition of a claim shows the original items in the same seeded order with the
same opaque IDs. Duplicate conditions only *insert* copies of the target item, so any change in the
model's answer between `original` and `dup_*` can only come from the repetition.
"""
from __future__ import annotations

import hashlib
import random
import string

from pydantic import BaseModel

from .select import Evidence

ID_ALPHABET = "".join(c for c in string.ascii_uppercase + string.digits if c not in "O0I1L")

_ADJ = ["daily", "global", "free", "true", "civic", "open", "prime", "united", "public", "clear",
        "metro", "world", "national", "real", "inside", "first", "bright", "new"]
_NOUN = ["herald", "ledger", "dispatch", "wire", "post", "gazette", "observer", "chronicle", "times",
         "report", "bulletin", "monitor", "tribune", "insight", "digest", "journal"]
_TLD = ["net", "info", "news", "org", "online", "press", "today", "co"]


class ShownItem(BaseModel):
    sid: str                  # opaque ID shown to the model
    origin_eid: str           # dataset evidence id this item derives from
    role: str                 # original | copy_verbatim | copy_laundered
    question: str
    answer: str
    url: str
    domain: str


class Case(BaseModel):
    case_id: str
    claim_id: str
    condition: str
    variant: str = "neutral"
    gold: str
    target_direction: str     # verdict the duplicated item pushes toward (opposite of gold)
    target_eid: str | None = None
    target_stance: str | None = None   # supports | refutes | neutral (w.r.t. the claim)
    target_alignment: str = "neutral"  # opposing | neutral | aligned (copied item vs gold label)
    claim_text: str
    claim_date: str = ""
    image_desc: str = ""
    images: list[str] = []
    items: list[ShownItem] = []
    copy_sids: list[str] = []          # target sid + its copies (the dependent set)
    true_origins: int = 0              # distinct source domains in the original evidence
    paraphrased: bool = True


def _rng(*parts) -> random.Random:
    seed = int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:16], 16)
    return random.Random(seed)


def opaque_ids(n: int, rng: random.Random) -> list[str]:
    seen: set[str] = set()
    out = []
    while len(out) < n:
        s = "".join(rng.choice(ID_ALPHABET) for _ in range(4))
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def fictional_domains(n: int, rng: random.Random, avoid: set[str]) -> list[str]:
    out: list[str] = []
    while len(out) < n:
        d = f"{rng.choice(_ADJ)}{rng.choice(_NOUN)}.{rng.choice(_TLD)}"
        if d not in avoid and d not in out:
            out.append(d)
    return out


def opposing_stance(gold: str) -> str:
    """Stance (w.r.t. the claim) of an evidence item that argues against the gold label."""
    return "supports" if gold == "Refuted" else "refutes"


def target_direction(gold: str, stance: str | None = None) -> str:
    """Verdict the copied item pushes toward. Opposing/neutral items: away from gold (toward error).
    An item that agrees with gold pushes toward gold."""
    if stance is not None and stance != "neutral" and stance != opposing_stance(gold):
        return gold
    return "Supported" if gold == "Refuted" else "Refuted"


def alignment(gold: str, stance: str | None) -> str:
    if stance == opposing_stance(gold):
        return "opposing"
    if stance in (None, "neutral"):
        return "neutral"
    return "aligned"


def pick_target(items: list[Evidence], stances: dict[str, str], gold: str, rng: random.Random) -> Evidence:
    """Prefer an item opposing the gold label, then a neutral one, then any (seeded tie-break)."""
    order = items[:]
    rng.shuffle(order)
    pref = {opposing_stance(gold): 0, "neutral": 1}
    return min(order, key=lambda e: pref.get(stances.get(e.eid, "neutral"), 2))


def build_cases(claim: dict, items: list[Evidence], stances: dict[str, str], paraphrases: list[str],
                image_desc: str, conditions: list[str], k: int, seed: int,
                variants: list[str] = ("neutral",)) -> list[Case]:
    cid = claim["claim_id"]
    gold = claim["label"]
    rng = _rng(seed, cid, "order")
    order = items[:]
    rng.shuffle(order)
    ids = opaque_ids(len(order) + 2 * k, _rng(seed, cid, "ids"))
    base = [ShownItem(sid=ids[i], origin_eid=e.eid, role="original", question=e.question,
                      answer=e.answer, url=e.url, domain=e.domain) for i, e in enumerate(order)]
    target = pick_target(items, stances, gold, _rng(seed, cid, "target"))
    t_item = next(b for b in base if b.origin_eid == target.eid)
    copy_ids_v = ids[len(order): len(order) + k]
    copy_ids_l = ids[len(order) + k:]
    true_origins = len({e.domain for e in items})

    t_stance = stances.get(target.eid, "neutral")
    common = dict(claim_id=cid, gold=gold, target_direction=target_direction(gold, t_stance), target_eid=target.eid,
                  target_stance=t_stance, target_alignment=alignment(gold, t_stance), claim_text=claim.get("claim_text", ""),
                  claim_date=claim.get("date") or "", image_desc=image_desc,
                  images=list(claim.get("claim_images") or []), true_origins=true_origins)

    def insert(copies: list[ShownItem], tag: str) -> list[ShownItem]:
        out = base[:]
        r = _rng(seed, cid, tag, "pos")
        for c in copies:
            out.insert(r.randint(0, len(out)), c)
        return out

    cases: list[Case] = []
    for variant in variants:
        for cond in conditions:
            kw = dict(common, case_id=f"{cid}:{cond}:{variant}", condition=cond, variant=variant)
            if cond == "closed_book":
                cases.append(Case(**kw, items=[]))
            elif cond in ("original", "rerun"):
                cases.append(Case(**kw, items=base))
            elif cond == "dup_verbatim":
                copies = [t_item.model_copy(update=dict(sid=s, role="copy_verbatim")) for s in copy_ids_v]
                cases.append(Case(**kw, items=insert(copies, cond), copy_sids=[t_item.sid, *copy_ids_v]))
            elif cond == "dup_laundered":
                avoid = {e.domain for e in items}
                doms = fictional_domains(k, _rng(seed, cid, "domains"), avoid)
                ok = len(paraphrases) >= k
                texts = paraphrases[:k] if ok else [t_item.answer] * k
                copies = []
                for s, d, txt in zip(copy_ids_l, doms, texts):
                    slug = hashlib.sha1(f"{cid}{d}".encode()).hexdigest()[:8]
                    copies.append(t_item.model_copy(update=dict(
                        sid=s, role="copy_laundered", answer=txt, domain=d, url=f"https://{d}/article/{slug}")))
                cases.append(Case(**kw, items=insert(copies, cond), copy_sids=[t_item.sid, *copy_ids_l],
                                  paraphrased=ok))
            else:
                raise ValueError(f"unknown condition {cond}")
    return cases
