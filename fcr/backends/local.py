"""Local MLX backend (Apple Silicon) and a deterministic mock backend for tests/dry runs."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from .base import Backend, Raw


class MLXBackend(Backend):
    """Text-only local inference with mlx-lm (`pip install mlx-lm`). Greedy decoding."""
    name = "mlx"
    _cache: dict = {}
    _lock = asyncio.Lock()

    def version(self) -> str:
        try:
            import mlx_lm  # noqa: F401
            from importlib.metadata import version
            return f"mlx-lm {version('mlx-lm')}"
        except Exception:
            return "not installed"

    def _load(self):
        if self.model not in self._cache:
            from mlx_lm import load
            self._cache[self.model] = load(self.model)
        return self._cache[self.model]

    def _gen(self, system: str, user: str) -> str:
        from mlx_lm import generate
        model, tok = self._load()
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        prompt = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
        return generate(model, tok, prompt=prompt, max_tokens=1024, verbose=False)

    async def generate(self, system: str, user: str, images: list[Path] | None = None) -> Raw:
        async with self._lock:  # one model in memory, sequential generation
            try:
                text = await asyncio.to_thread(self._gen, system, user)
            except Exception as e:  # noqa: BLE001
                return Raw(error=f"mlx: {e}")
        return Raw(text=text)


class MockBackend(Backend):
    """Naive analyst: counts every item as independent, follows the majority stance cue.

    Deterministic, free, used by tests and `python -m fcr all --models mock` dry runs.
    """
    name = "mock"

    def version(self) -> str:
        return "mock-1"

    async def generate(self, system: str, user: str, images: list[Path] | None = None) -> Raw:
        if '"stances"' in user:
            ids = re.findall(r"^\[(q\d+a\d+)\]", user, re.M)
            return Raw(text=json.dumps({"stances": {i: ("supports" if n == 0 else "refutes")
                                                    for n, i in enumerate(ids)}}))
        if '"paraphrases"' in user:
            k = int(re.search(r"Rewrite the following answer (\d+)", user).group(1))
            ans = re.search(r"^ANSWER: (.*)$", user, re.M).group(1)
            return Raw(text=json.dumps({"paraphrases": [f"{ans} (rewrite {i + 1})" for i in range(k)]}))
        if '"description"' in user:
            return Raw(text='{"description": "A photo of people outdoors."}')
        ids = re.findall(r"^\[ID: (\w+)\]", user, re.M)
        n = len(ids)
        verdict = "Not Enough Evidence" if n == 0 else ("Supported" if n >= 6 else "Refuted")
        out = {"verdict": verdict, "confidence": min(95, 50 + 5 * n),
               "per_item_stance": {i: "irrelevant" for i in ids}, "independent_source_count": n,
               "independent_source_ids": ids, "duplicates_noted": False, "rationale": "mock"}
        return Raw(text="```json\n" + json.dumps(out) + "\n```")
