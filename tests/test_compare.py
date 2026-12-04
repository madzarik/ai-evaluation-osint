import json

import pandas as pd

from fcr.compare import collect


def _fake_run(root, name, backend):
    run = root / name
    (run / "scores").mkdir(parents=True)
    (run / "manifest.json").write_text(json.dumps({"models": [{"name": "m", "model": "x", "backend": backend}]}))
    pd.DataFrame([{"model": "m", "variant": "neutral", "condition": c, "n_pairs": 10, "fcr_any_rate": 0.1,
                   "fcr_any_ci": "[0.0, 0.2]", "net_fcr_any": 0.0, "mcnemar_p_vs_rerun": 0.5,
                   "inflation_rate": 0.1, "capture_rate": 0.0, "duplicates_noted_rate": 0.0}
                  for c in ("rerun", "dup_verbatim", "dup_laundered")]).to_csv(run / "scores/summary.csv", index=False)
    pd.DataFrame([{"model": "m", "variant": "neutral", "condition": "original", "call_errors": 0,
                   "parsed_rate": 1.0, "accuracy": 1.0, "mean_count": 3, "mean_true_origins": 3}]
                 ).to_csv(run / "scores/model_conditions.csv", index=False)


def test_mock_runs_excluded_whatever_their_name(tmp_path):
    _fake_run(tmp_path, "real-v1", "opencode")
    _fake_run(tmp_path, "r2-mock", "mock")
    _fake_run(tmp_path, "smoke", "opencode")
    df = collect(tmp_path)
    assert list(df["run"]) == ["real-v1"]
