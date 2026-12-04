"""CLI: python -m fcr {download,prepare,run,score,maps,all,doctor}"""
from __future__ import annotations

import argparse
import datetime as dt
import shutil
import subprocess
import sys

from .config import ROOT, load_settings


def main(argv=None):
    import signal
    # turn SIGTERM/SIGHUP into a normal exit so atexit stops the private `opencode serve`
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(143))
    ap = argparse.ArgumentParser(prog="fcr", description="False Corroboration Rate evaluation harness")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download", help="download pinned AVerImaTeC snapshot and verify hashes")
    d.add_argument("--force", action="store_true")
    p = sub.add_parser("prepare", help="select claims, helper annotations, build cases")
    p.add_argument("--no-helper", action="store_true", help="skip helper model (no stances/paraphrases/captions)")
    for name in ("run", "all"):
        r = sub.add_parser(name, help="evaluate models" if name == "run" else "prepare+run+score+maps")
        r.add_argument("--name", default=None, help="run name (default: timestamp)")
        r.add_argument("--models", nargs="*", help="model names from settings.toml (default: enabled)")
        r.add_argument("--with-images", action="store_true", help="attach claim images (vision models)")
        r.add_argument("--limit", type=int, help="only the first N claims (smoke tests)")
        r.add_argument("--conditions", nargs="*", help="subset of conditions")
        if name == "all":
            r.add_argument("--no-helper", action="store_true")
    for name in ("score", "maps"):
        x = sub.add_parser(name)
        x.add_argument("run_name")
    sub.add_parser("compare", help="one table across all scored runs -> results/fcr_comparison.{csv,md}")
    w = sub.add_parser("watch", help="live progress bar for a run started elsewhere (e.g. in the background)")
    w.add_argument("run_name")
    sub.add_parser("doctor", help="check CLIs, auth and data")
    a = ap.parse_args(argv)
    s = load_settings()

    from . import pipeline
    cases_path = s.derived_dir / "cases.jsonl"
    if a.cmd == "download":
        from .data import download
        for f, h in download(s, a.force).items():
            print(f"{h}  {f}")
    elif a.cmd == "prepare":
        pipeline.run(pipeline.prepare(s, a.no_helper))
    elif a.cmd in ("run", "all"):
        if a.cmd == "all":
            pipeline.run(pipeline.prepare(s, a.no_helper))
        name = a.name or dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        run_dir = pipeline.run(pipeline.run_models(s, name, a.models, a.with_images, a.limit, a.conditions))
        if a.cmd == "all":
            _score(s, run_dir, cases_path)
    elif a.cmd == "score":
        _score(s, ROOT / "runs" / a.run_name, cases_path, maps=False)
    elif a.cmd == "maps":
        from .maps import make_maps
        print(make_maps(ROOT / "runs" / a.run_name, cases_path))
    elif a.cmd == "compare":
        from .compare import collect, write
        csv, md = write(collect())
        print(md.read_text())
        print(f"-> {csv}")
    elif a.cmd == "watch":
        watch(ROOT / "runs" / a.run_name)
    elif a.cmd == "doctor":
        doctor(s)


def _score(s, run_dir, cases_path, maps=True):
    from .score import score_run
    out = score_run(run_dir, cases_path, s.scoring.tau, s.scoring.bootstrap, s.scoring.seed)
    print(out["summary_md"].read_text())
    if maps:
        from .maps import make_maps
        print(f"maps -> {make_maps(run_dir, cases_path)}")


def watch(run_dir):
    """Render runs/<name>/progress.json as a live bar until the run finishes."""
    import json
    import time

    from tqdm import tqdm
    path = run_dir / "progress.json"
    while not path.exists():
        print(f"waiting for {path} ...", end="\r")
        time.sleep(1)
    p = json.loads(path.read_text())
    bar = tqdm(total=p["total"], desc=run_dir.name, unit="call", dynamic_ncols=True)
    bar.start_t = p["start"]   # ETA measured from when the run started
    while True:
        try:
            p = json.loads(path.read_text())
        except (json.JSONDecodeError, FileNotFoundError):
            time.sleep(0.5)
            continue
        bar.n = p["done"]
        bar.set_postfix(ok=p["ok"], cached=p["cached"], err=p["err"], retries=p["retries"], running=p["running"])
        bar.refresh()
        if p["done"] >= p["total"]:
            break
        if time.time() - p["updated"] > 600:
            print("\nno progress for 10 minutes; is the run still alive?")
            break
        time.sleep(1)
    bar.close()


def doctor(s):
    for tool in ("opencode", "codex", "claude"):
        path = shutil.which(tool)
        ver = subprocess.run([tool, "--version"], capture_output=True, text=True).stdout.strip() if path else "-"
        print(f"{tool:9s} {'ok' if path else 'MISSING':8s} {ver}")
    if shutil.which("opencode"):
        print(subprocess.run(["opencode", "auth", "list"], capture_output=True, text=True).stdout.strip())
    try:
        from .data import verify
        verify(s)
        print("data      ok (hashes match SHA256SUMS)")
    except SystemExit as e:
        print(f"data      {e}")
    print("models    " + ", ".join(f"{m.name}[{m.backend}]" for m in s.enabled_models()))
    print("smoke test: python -m fcr run --name smoke-<name> --limit 2 --models <name>")


if __name__ == "__main__":
    sys.exit(main())
