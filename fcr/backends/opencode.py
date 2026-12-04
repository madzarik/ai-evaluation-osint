"""OpenCode CLI backend: `opencode run --server <isolated server> --agent fcr --format json`.

Why an isolated server:
* Efficiency: one long-lived `opencode serve`, many concurrent `opencode run --server` calls, no cold start.
* Validity: OpenCode normally injects the user's global config, agents, plugins, skills and AGENTS.md
  into every prompt. We start the server with XDG_CONFIG_HOME pointing at an empty runtime directory
  outside the project, so the only config is the generated opencode.json below (agents `fcr` and
  `fcr-helper`: no tools, every permission denied, temperature 0, our system prompt). Auth is read
  from OpenCode's data dir, so your stored OpenCode Go login keeps working.
"""
from __future__ import annotations

import asyncio
import atexit
import json
import os
import secrets
import socket
import subprocess
from pathlib import Path

from .base import Backend, Raw, looks_retryable, run_cmd

RUNTIME = Path(os.environ.get("FCR_OPENCODE_RUNTIME", Path.home() / ".cache" / "fcr" / "opencode-runtime"))


def opencode_config() -> dict:
    from ..prompts import HELPER_SYSTEM, SYSTEM
    agent = lambda prompt, desc: {  # noqa: E731
        "mode": "primary", "description": desc, "prompt": prompt, "temperature": 0,
        "permission": {"*": "deny"}, "tools": {"*": False},
    }
    return {
        "$schema": "https://opencode.ai/config.json",
        "autoupdate": False,
        "share": "disabled",
        "agent": {
            "fcr": agent(SYSTEM, "FCR evaluated model: no tools"),
            "fcr-helper": agent(HELPER_SYSTEM, "FCR helper annotator: no tools"),
        },
    }


class _Server:
    """One isolated `opencode serve` per Python process, started lazily."""

    def __init__(self):
        self.url: str | None = None
        self.proc: subprocess.Popen | None = None
        self.password = secrets.token_urlsafe(24)
        self._lock = asyncio.Lock()

    def env(self) -> dict:
        # PWD matters: opencode resolves the project directory from $PWD, not getcwd().
        return {"PWD": str(RUNTIME), "XDG_CONFIG_HOME": str(RUNTIME / "xdg"), "OPENCODE_PASSWORD": self.password,
                "OPENCODE_DISABLE_CLAUDE_CODE": "1", "OPENCODE_DISABLE_AUTOUPDATE": "1"}

    async def ensure(self) -> str:
        async with self._lock:
            if self.url and self.proc and self.proc.poll() is None:
                return self.url
            (RUNTIME / "xdg" / "opencode").mkdir(parents=True, exist_ok=True)
            (RUNTIME / "opencode.json").write_text(json.dumps(opencode_config(), indent=2))
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            log = open(RUNTIME / "serve.log", "w")
            self.proc = subprocess.Popen(
                ["opencode", "serve", "--hostname", "127.0.0.1", "--port", str(port)],
                cwd=RUNTIME, env={**os.environ, **self.env()}, stdout=log, stderr=subprocess.STDOUT)
            atexit.register(self.stop)
            self.url = f"http://127.0.0.1:{port}"
            for _ in range(100):
                await asyncio.sleep(0.2)
                if "listening" in (RUNTIME / "serve.log").read_text():
                    return self.url
                if self.proc.poll() is not None:
                    break
            raise RuntimeError(f"opencode serve failed to start; see {RUNTIME / 'serve.log'}")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


SERVER = _Server()


def parse_events(stdout: str) -> Raw:
    texts, meta, error = [], {}, None
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        t = ev.get("type")
        part = ev.get("part") or {}
        if ev.get("sessionID"):
            meta.setdefault("session_id", ev["sessionID"])
        if t == "text" or part.get("type") == "text":
            if part.get("text"):
                texts.append(part["text"])
        elif t == "error":
            e = ev.get("error") or {}
            error = f"{e.get('type', 'error')}: {e.get('message', '')} (status {e.get('status')})"
        elif t in ("step_finish", "step-finish") or part.get("type") == "step-finish":
            for k in ("tokens", "cost"):
                if k in part:
                    meta[k] = part[k]
    if error:   # an error event invalidates any partial text
        return Raw(error=error, retryable=looks_retryable(error), meta=meta)
    text = "".join(texts)
    if not text.strip():
        return Raw(error="empty response (no text part)", retryable=True, meta=meta)
    return Raw(text=text, meta=meta)


class OpenCodeBackend(Backend):
    name = "opencode"
    agent = "fcr"

    def version(self) -> str:
        try:
            return subprocess.run(["opencode", "--version"], capture_output=True, text=True).stdout.strip()
        except FileNotFoundError:
            return "not installed"

    async def generate(self, system: str, user: str, images: list[Path] | None = None) -> Raw:
        # The system prompt is fixed by the agent definition (see opencode_config); `system` is
        # still part of the cache key upstream, so changing prompts/system.md invalidates the cache.
        url = await SERVER.ensure()
        argv = ["opencode", "run", "--server", url, "--agent", self.agent, "-m", self.model,
                "--format", "json", "--archived", *self.args]
        for img in images or []:
            argv += ["-f", str(Path(img).resolve())]
        argv += ["--", user]
        code, out, err = await run_cmd(argv, None, self.timeout_s, cwd=RUNTIME, env=SERVER.env())
        raw = parse_events(out)
        if code != 0 and not raw.text and not raw.error:
            msg = (err or out)[-500:]
            return Raw(error=f"exit {code}: {msg}", retryable=looks_retryable(msg) or code == -9)
        return raw


class OpenCodeHelperBackend(OpenCodeBackend):
    agent = "fcr-helper"
