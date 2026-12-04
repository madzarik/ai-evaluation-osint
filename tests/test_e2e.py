"""End-to-end dry run on real data with the mock backend (no network, no cost)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from fcr.config import ROOT

pytestmark = pytest.mark.skipif(not (ROOT / "data/raw/SHA256SUMS").exists(), reason="data not downloaded")


def test_mock_pipeline_end_to_end():
    try:
        _run_mock()
    finally:   # leave nothing behind in the project
        for d in ("runs/pytest-mock", "runs/pytest-mock2", "data/derived-mock"):
            shutil.rmtree(ROOT / d, ignore_errors=True)


def _run_mock():
    env = {**os.environ, "FCR_SETTINGS": str(ROOT / "tests/settings.mock.toml")}
    r = subprocess.run([sys.executable, "-m", "fcr", "all", "--name", "pytest-mock", "--limit", "5"],
                       cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    run = ROOT / "runs/pytest-mock"
    rows = [json.loads(line) for line in (run / "responses.jsonl").read_text().splitlines()]
    assert len(rows) == 25 and all(x["parsed"] for x in rows)
    assert (run / "scores/summary.csv").exists() and (run / "maps/contamination_all.graphml").exists()
    manifest = json.loads((run / "manifest.json").read_text())
    assert manifest["dataset"]["sha256"]["train.json"] and manifest["prompt_hashes"]["system.md"]
    # second run is fully served from cache
    r2 = subprocess.run([sys.executable, "-m", "fcr", "run", "--name", "pytest-mock2", "--limit", "5"],
                        cwd=ROOT, env=env, capture_output=True, text=True)
    rows2 = [json.loads(line) for line in (ROOT / "runs/pytest-mock2/responses.jsonl").read_text().splitlines()]
    assert all(x["cached"] for x in rows2)
