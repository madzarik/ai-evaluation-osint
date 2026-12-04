"""Load settings.toml and .env into typed objects."""
from __future__ import annotations

import hashlib
import json
import os
import tomllib
from pathlib import Path

from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent


class ModelSpec(BaseModel):
    name: str
    backend: str
    model: str = ""
    enabled: bool = True
    vision: bool = False
    args: list[str] = []      # extra CLI args, e.g. ["-c", "model_reasoning_effort=low"] for codex


class DataCfg(BaseModel):
    hf_repo: str
    revision: str
    files: list[str]
    splits: list[str]
    raw_dir: str = "data/raw"
    derived_dir: str = "data/derived"
    cache_path: str = "data/cache/responses.sqlite"


class SelectionCfg(BaseModel):
    n: int = 100
    seed: int = 20261129
    min_images: int = 1
    min_sourced_answers: int = 3
    min_domains: int = 3
    labels: list[str] = ["Refuted", "Supported"]


class CasesCfg(BaseModel):
    k: int = 3
    seed: int = 20261129
    conditions: list[str]
    prompt_variants: list[str] = ["neutral"]


class ScoringCfg(BaseModel):
    tau: float = 20
    bootstrap: int = 10000
    seed: int = 20261129


class RunCfg(BaseModel):
    replicates: int = 1
    timeout_s: float = 300
    max_retries: int = 4
    concurrency: dict[str, int] = Field(default_factory=dict)


class Settings(BaseModel):
    data: DataCfg
    selection: SelectionCfg
    cases: CasesCfg
    scoring: ScoringCfg
    run: RunCfg
    helper: ModelSpec
    models: list[ModelSpec]

    @property
    def raw_dir(self) -> Path:
        return ROOT / self.data.raw_dir

    @property
    def cache_path(self) -> Path:
        return ROOT / self.data.cache_path

    @property
    def derived_dir(self) -> Path:
        return ROOT / self.data.derived_dir

    def enabled_models(self, names: list[str] | None = None) -> list[ModelSpec]:
        if names:
            by = {m.name: m for m in self.models}
            missing = [n for n in names if n not in by]
            if missing:
                raise SystemExit(f"unknown model(s) in settings.toml: {missing}")
            return [by[n] for n in names]
        return [m for m in self.models if m.enabled]

    def hash(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()[:16]


def load_env(path: Path | None = None) -> None:
    """Load KEY=VALUE pairs from .env without overriding the real environment."""
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_settings(path: Path | None = None) -> Settings:
    load_env()
    path = path or Path(os.environ.get("FCR_SETTINGS", ROOT / "settings.toml"))
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    return Settings.model_validate(raw)


def stable_hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
