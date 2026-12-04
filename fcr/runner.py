"""Concurrent, cached, resumable execution of model calls."""
from __future__ import annotations

import asyncio
import hashlib
import json
import random
import sys
import time

from tqdm.auto import tqdm
from dataclasses import dataclass, field
from pathlib import Path

from .backends import Backend, Raw
from .cache import Cache
from .config import stable_hash


@dataclass
class Job:
    backend: Backend
    system: str
    user: str
    images: list[Path] = field(default_factory=list)
    salt: str = ""            # e.g. case_id + replicate: makes the `rerun` condition a fresh call
    tag: dict = field(default_factory=dict)   # carried through to the result (case_id, model name...)

    def request(self) -> dict:
        return {"backend": self.backend.name, "model": self.backend.model, "agent": getattr(self.backend, "agent", None),
                "args": self.backend.args, "extra": self.backend.cache_extra(),
                "system": self.system, "user": self.user,
                "images": [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in self.images],
                "params": {"temperature": 0}, "salt": self.salt}

    def key(self) -> str:
        return stable_hash(self.request())


@dataclass
class Result:
    job: Job
    raw: Raw
    cached: bool
    key: str
    latency_s: float = 0.0


class _Breaker:
    """Stop calling a model after N consecutive non-retryable errors with zero successes."""

    def __init__(self, n: int = 5):
        self.n, self.fails, self.ok, self.open = n, {}, set(), set()

    def record(self, model: str, raw: Raw):
        if raw.error is None:
            self.ok.add(model)
            self.fails[model] = 0
        elif not raw.retryable:
            self.fails[model] = self.fails.get(model, 0) + 1
            if model not in self.ok and self.fails[model] >= self.n:
                self.open.add(model)


async def execute(jobs: list[Job], cache: Cache, concurrency: dict[str, int], max_retries: int = 4,
                  label: str = "calls", progress_path: Path | None = None) -> list[Result]:
    sems = {k: asyncio.Semaphore(v) for k, v in concurrency.items()}
    default = asyncio.Semaphore(4)
    breaker = _Breaker()
    stats = {"ok": 0, "cached": 0, "err": 0, "retries": 0}
    in_flight: dict[str, int] = {}
    total, t0 = len(jobs), time.time()
    tty = sys.stderr.isatty()
    bar = tqdm(total=total, desc=label, unit="call", file=sys.stderr, dynamic_ncols=True,
               smoothing=0.05, disable=not tty, mininterval=0.5)

    def tick(kind: str):
        stats[kind] += 1
        n = stats["ok"] + stats["cached"] + stats["err"]
        bar.set_postfix({**stats, "running": sum(in_flight.values())}, refresh=False)
        bar.update(1)
        if progress_path is not None:
            tmp = progress_path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"label": label, "done": n, "total": total, "start": t0,
                                       "updated": time.time(), **stats, "running": sum(in_flight.values())}))
            tmp.replace(progress_path)
        if not tty and (n % 25 == 0 or n == total):
            # non-interactive (log file / conda run): plain progress lines instead of a bar
            el = time.time() - t0
            eta = el / n * (total - n)
            print(f"[{label}] {n}/{total} ({100 * n / total:.0f}%) ok={stats['ok']} cached={stats['cached']} "
                  f"err={stats['err']} retries={stats['retries']} elapsed={el:.0f}s eta={eta:.0f}s",
                  file=sys.stderr, flush=True)

    async def one(job: Job) -> Result:
        key = job.key()
        hit = cache.get(key)
        if hit is not None:
            tick("cached")
            return Result(job, Raw(text=hit["text"], meta=hit["meta"]), True, key)
        mid = f"{job.backend.name}/{job.backend.model}"
        raw = Raw(error="not run")
        start = time.time()
        async with sems.get(job.backend.name, default):
            in_flight[mid] = in_flight.get(mid, 0) + 1
            for attempt in range(max_retries + 1):
                if mid in breaker.open:
                    raw = Raw(error=f"aborted: repeated non-retryable errors for {mid}")
                    break
                try:
                    raw = await job.backend.generate(job.system, job.user, job.images)
                except Exception as e:  # noqa: BLE001 - one failing call must not kill the run
                    raw = Raw(error=f"{type(e).__name__}: {e}", retryable=False)
                if raw.error is None or not raw.retryable:
                    break
                stats["retries"] += 1
                await asyncio.sleep(min(120, 5 * 2 ** attempt) * (0.5 + random.random()))
            in_flight[mid] -= 1
        breaker.record(mid, raw)
        if raw.error is None:
            cache.put(key, job.backend.name, job.backend.model, job.request(), raw.text, raw.meta)
        tick("ok" if raw.error is None else "err")
        return Result(job, raw, False, key, time.time() - start)

    try:
        return await asyncio.gather(*(one(j) for j in jobs))
    finally:
        bar.close()
