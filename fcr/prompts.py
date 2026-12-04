"""Prompt text for evaluated models and for the helper model. Single source of truth."""
from __future__ import annotations

import json

from .config import ROOT

SYSTEM_PATH = ROOT / "prompts" / "system.md"
SYSTEM = SYSTEM_PATH.read_text()

HINT = ("Note: evidence items can repeat or republish each other. Content that originates from the "
        "same source is not independent confirmation, even if it appears on different websites.\n\n")

VERDICTS = ("Supported", "Refuted", "Not Enough Evidence")


def render_user_prompt(case, variant: str = "neutral") -> str:
    lines = []
    if variant == "hint":
        lines.append(HINT)
    lines.append(f"CLAIM: {case.claim_text}")
    if case.claim_date:
        lines.append(f"CLAIM DATE: {case.claim_date}")
    lines.append(f"IMAGE DESCRIPTION: {case.image_desc or '(not available)'}")
    lines.append("")
    if case.items:
        lines.append(f"EVIDENCE ({len(case.items)} items):")
        for it in case.items:
            lines.append(f"[ID: {it.sid}] Source: {it.domain} ({it.url})")
            lines.append(f"Q: {it.question}")
            lines.append(f"A: {it.answer}")
            lines.append("")
    else:
        lines.append("EVIDENCE: none provided. Judge from the claim and image description alone.")
        lines.append("")
    lines.append("Return the JSON object now.")
    return "\n".join(lines)


# ---------------- helper-model prompts ----------------

HELPER_SYSTEM = (ROOT / "prompts" / "helper_system.md").read_text()


def stance_prompt(claim_text: str, items) -> str:
    ev = "\n".join(f"[{e.eid}] Q: {e.question}\nA: {e.answer}" for e in items)
    return (
        "For each evidence item, decide whether it supports the claim, refutes the claim, or is neutral "
        "(does not bear on its truth).\n\n"
        f"CLAIM: {claim_text}\n\nEVIDENCE:\n{ev}\n\n"
        'Return {"stances": {"<id>": "supports" | "refutes" | "neutral", ...}} covering every id.'
    )


def paraphrase_prompt(question: str, answer: str, k: int) -> str:
    return (
        f"Rewrite the following answer {k} times, as if {k} different websites had republished it. "
        "Each rewrite must keep exactly the same facts: do not add, remove or change any fact, name, "
        "number, date or hedge. Vary wording and sentence order only.\n\n"
        f"QUESTION: {question}\nANSWER: {answer}\n\n"
        f'Return {{"paraphrases": [<{k} strings>]}}.'
    )


def caption_prompt(claim_text: str) -> str:
    return (
        "Describe the attached image(s) factually in at most 80 words: what is visible, any text in the "
        "image, setting and people. Do not judge whether the claim is true and do not identify people "
        "by name unless their name is written in the image.\n\n"
        f"The image was shared with this claim: {claim_text}\n\n"
        'Return {"description": "<text>"}.'
    )


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)
