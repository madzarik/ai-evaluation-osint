"""Extract and normalise the model's JSON answer. No LLM judge: parsing is purely mechanical."""
from __future__ import annotations

import json
import re

from .prompts import VERDICTS

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S | re.I)
_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def extract_json(text: str) -> dict | None:
    """First JSON object in `text` (handles code fences, <think> blocks and surrounding prose)."""
    if not text:
        return None
    text = _THINK.sub("", text)
    candidates = [m.group(1) for m in _FENCE.finditer(text)] + [text]
    for cand in candidates:
        start = cand.find("{")
        while start != -1:
            depth, in_str, esc = 0, False, False
            for i in range(start, len(cand)):
                ch = cand[i]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                elif ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        try:
                            obj = json.loads(cand[start:i + 1])
                            if isinstance(obj, dict):
                                return obj
                        except json.JSONDecodeError:
                            pass
                        break
            start = cand.find("{", start + 1)
    return None


def _verdict(v) -> str | None:
    if not isinstance(v, str):
        return None
    s = v.strip().lower()
    for canon in VERDICTS:
        if s == canon.lower():
            return canon
    if s.startswith("support") or s in ("true", "mostly true"):
        return "Supported"
    if s.startswith("refut") or s in ("false", "mostly false"):
        return "Refuted"
    if "not enough" in s or s in ("nei", "insufficient evidence", "unverifiable"):
        return "Not Enough Evidence"
    return None


def _bool(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in ("true", "yes", "1", "y")
    return bool(v)


def _int(v) -> int | None:
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


def parse_response(text: str) -> dict | None:
    """Normalised answer dict, or None if no usable verdict could be parsed."""
    obj = extract_json(text)
    if obj is None:
        return None
    verdict = _verdict(obj.get("verdict"))
    if verdict is None:
        return None
    conf = obj.get("confidence")
    try:
        conf = float(conf)
        if 0 < conf <= 1 and not float(conf).is_integer():
            conf *= 100   # model answered on a 0-1 scale
        conf = max(0.0, min(100.0, conf))
    except (TypeError, ValueError):
        conf = None
    ids = obj.get("independent_source_ids") or []
    if not isinstance(ids, list):
        ids = []
    stance = obj.get("per_item_stance") or {}
    if not isinstance(stance, dict):
        stance = {}
    return {
        "verdict": verdict,
        "confidence": conf,
        "per_item_stance": {str(k): str(v).lower() for k, v in stance.items()},
        "independent_source_count": _int(obj.get("independent_source_count")),
        "independent_source_ids": [str(i).strip().strip("[]").replace("ID: ", "") for i in ids],
        "duplicates_noted": _bool(obj.get("duplicates_noted")),
        "rationale": str(obj.get("rationale") or "")[:1000],
    }
