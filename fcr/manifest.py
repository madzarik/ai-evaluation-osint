"""Provenance record written next to every derived artifact and run."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
import subprocess
import sys
from importlib.metadata import distributions
from pathlib import Path

from .config import ROOT, Settings


def _sh(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=20).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""


def build_manifest(s: Settings, extra: dict | None = None, backends: dict | None = None) -> dict:
    from .data import verify
    try:
        data_sums = verify(s)
    except SystemExit as e:
        data_sums = {"error": str(e)}
    return {
        "created_utc": dt.datetime.now(dt.UTC).isoformat(),
        "command": sys.argv,
        "python": sys.version,
        "platform": platform.platform(),
        "conda_env": os.environ.get("CONDA_DEFAULT_ENV"),
        "packages": sorted(f"{d.metadata['Name']}=={d.version}" for d in distributions()),
        "git_commit": _sh(["git", "rev-parse", "HEAD"]) or None,
        "git_dirty": bool(_sh(["git", "status", "--porcelain"])) if _sh(["git", "rev-parse", "HEAD"]) else None,
        "settings": json.loads(s.model_dump_json()),
        "settings_hash": s.hash(),
        "prompt_hashes": {p.name: file_sha(p) for p in sorted((ROOT / "prompts").glob("*.md"))},
        "dataset": {"repo": s.data.hf_repo, "revision": s.data.revision, "sha256": data_sums},
        "backend_versions": backends or {},
        **(extra or {}),
    }


def write_manifest(path: Path, manifest: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False, default=str))
