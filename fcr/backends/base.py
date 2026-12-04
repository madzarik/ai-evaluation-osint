"""Common backend interface: one async call -> raw text (or error)."""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Raw:
    text: str = ""
    error: str | None = None
    retryable: bool = False
    meta: dict = field(default_factory=dict)   # tokens, cost, session id, latency...


class Backend:
    name = "base"

    def __init__(self, model: str, timeout_s: float = 300, args: list[str] | None = None):
        self.model = model
        self.timeout_s = timeout_s
        self.args = list(args or [])

    def version(self) -> str:
        return ""

    def cache_extra(self) -> dict:
        """Anything besides model/args/prompts that changes what the model sees."""
        return {}

    async def generate(self, system: str, user: str, images: list[Path] | None = None) -> Raw:
        raise NotImplementedError


async def run_cmd(argv: list[str], stdin: str | None, timeout: float, cwd: Path | None = None,
                  env: dict | None = None) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        *argv, cwd=cwd, env={**os.environ, **(env or {})},
        stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(stdin.encode() if stdin is not None else None), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return -9, "", f"timeout after {timeout}s"
    return proc.returncode, out.decode(errors="replace"), err.decode(errors="replace")


RETRY_MARKERS = ("429", "rate limit", "rate_limit", "timeout", "overloaded", "503", "502", "temporarily",
                 "ECONNRESET", "free-limit")


def looks_retryable(msg: str) -> bool:
    m = msg.lower()
    return any(k.lower() in m for k in RETRY_MARKERS)
