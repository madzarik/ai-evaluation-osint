"""Codex CLI and Claude Code CLI backends (non-interactive, no tools)."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from .base import Backend, Raw, looks_retryable, run_cmd

# Run CLIs from an empty directory so no project files (CLAUDE.md, AGENTS.md) leak into context.
NEUTRAL_CWD = Path(tempfile.gettempdir()) / "fcr-neutral-cwd"


def _ver(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()
    except FileNotFoundError:
        return "not installed"


class CodexBackend(Backend):
    name = "codex"

    def version(self) -> str:
        return _ver(["codex", "--version"])

    async def generate(self, system: str, user: str, images: list[Path] | None = None) -> Raw:
        NEUTRAL_CWD.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory() as td:
            last = Path(td) / "last.txt"
            argv = ["codex", "exec", "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
                    "--json", "-o", str(last)]
            if self.model:
                argv += ["-m", self.model]
            for img in images or []:
                argv += ["-i", str(img)]
            argv += self.args + ["-"]
            prompt = f"{system}\n\n---\n\n{user}"
            code, out, err = await run_cmd(argv, prompt, self.timeout_s, cwd=NEUTRAL_CWD)
            text = last.read_text() if last.exists() else ""
        meta = {}
        for line in out.splitlines():
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "turn.completed" and "usage" in ev:
                meta["tokens"] = ev["usage"]
        if not text:
            msg = (err or out)[-500:]
            return Raw(error=f"exit {code}: {msg}", retryable=looks_retryable(msg) or code == -9, meta=meta)
        return Raw(text=text, meta=meta)


class ClaudeBackend(Backend):
    name = "claude"

    def cache_extra(self) -> dict:
        return {"bare": bool(os.environ.get("ANTHROPIC_API_KEY")), "safe_mode": True}

    def version(self) -> str:
        return _ver(["claude", "--version"])

    async def generate(self, system: str, user: str, images: list[Path] | None = None) -> Raw:
        NEUTRAL_CWD.mkdir(exist_ok=True)
        argv = ["claude", "-p", "--output-format", "json", "--tools", "", "--no-session-persistence",
                "--system-prompt", system]
        # Keep personal CLAUDE.md, skills, plugins, hooks and MCP servers out of the evaluated context.
        # --bare is the cleanest but needs an API key; --safe-mode keeps the stored Claude login.
        argv.append("--bare" if os.environ.get("ANTHROPIC_API_KEY") else "--safe-mode")
        if self.model:
            argv += ["--model", self.model]
        argv += self.args
        if images:
            # claude -p has no image flag; the main arm uses text image descriptions instead.
            user = user + "\n\n(Images are not attached for this backend.)"
        code, out, err = await run_cmd(argv, user, self.timeout_s, cwd=NEUTRAL_CWD)
        try:
            res = json.loads(out)
        except json.JSONDecodeError:
            msg = (err or out)[-500:]
            return Raw(error=f"exit {code}: {msg}", retryable=looks_retryable(msg) or code == -9)
        meta = {k: res.get(k) for k in ("total_cost_usd", "usage", "session_id", "duration_ms") if k in res}
        if res.get("is_error"):
            msg = str(res.get("result") or res.get("subtype"))
            return Raw(error=msg, retryable=looks_retryable(msg), meta=meta)
        if not (res.get("result") or "").strip():
            return Raw(error="empty response", retryable=True, meta=meta)
        return Raw(text=res["result"], meta=meta)
