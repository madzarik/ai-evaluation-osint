"""prepare (select claims, helper annotations, cases) and run (evaluate models)."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from .backends import make_backend
from .cache import Cache
from .cases import _rng, build_cases, opposing_stance, pick_target
from .config import ROOT, Settings
from .data import image_path, load_claims, verify
from .manifest import build_manifest, write_manifest
from .parse import extract_json, parse_response
from .prompts import HELPER_SYSTEM, SYSTEM, caption_prompt, paraphrase_prompt, render_user_prompt, stance_prompt
from .runner import Job, execute
from .select import eligible, evidence_items, select_claims

MAX_IMAGES = 4


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True))


def _write_jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")


def _claim_images(s: Settings, claim: dict) -> list[Path]:
    paths = [image_path(s, n) for n in (claim.get("claim_images") or [])[:MAX_IMAGES]]
    return [p for p in paths if p.exists()]


async def prepare(s: Settings, no_helper: bool = False) -> Path:
    """Select claims, annotate (stance, paraphrase, caption) with the helper model, write cases.jsonl."""
    verify(s)
    out = s.derived_dir
    cache = Cache(s.cache_path)
    helper = make_backend(s.helper.backend, s.helper.model, s.run.timeout_s, helper=True, args=s.helper.args)
    conc = s.run.concurrency
    claims = load_claims(s)
    pool = [c for c in claims if eligible(c, s.selection)]
    items = {c["claim_id"]: evidence_items(c) for c in pool}
    print(f"eligible claims: {len(pool)}", file=sys.stderr)

    # 1) evidence stance (one call per eligible claim) -> which claims have an item opposing gold
    stances: dict[str, dict] = {}
    if not no_helper:
        jobs = [Job(helper, HELPER_SYSTEM, stance_prompt(c["claim_text"], items[c["claim_id"]]),
                    tag={"claim_id": c["claim_id"]}) for c in pool]
        for r in await execute(jobs, cache, conc, s.run.max_retries, "stance"):
            obj = extract_json(r.raw.text) or {}
            st = obj.get("stances") if isinstance(obj.get("stances"), dict) else {}
            stances[r.job.tag["claim_id"]] = {k: str(v).lower() for k, v in st.items()}
    has_target = {c["claim_id"]: opposing_stance(c["label"]) in stances.get(c["claim_id"], {}).values()
                  for c in pool}
    chosen = select_claims(claims, s.selection, has_target)
    print(f"selected {len(chosen)} claims; with opposing item: "
          f"{sum(has_target.get(c['claim_id'], False) for c in chosen)}", file=sys.stderr)

    # 2) target item per claim + paraphrases for the laundered copies; 3) image captions
    targets = {c["claim_id"]: pick_target(items[c["claim_id"]], stances.get(c["claim_id"], {}), c["label"],
                                          _rng(s.cases.seed, c["claim_id"], "target")) for c in chosen}
    paraphrases: dict[str, list[str]] = {}
    captions: dict[str, str] = {}
    if not no_helper:
        pj = [Job(helper, HELPER_SYSTEM, paraphrase_prompt(t.question, t.answer, s.cases.k), tag={"claim_id": cid})
              for cid, t in targets.items()]
        cj = [Job(helper, HELPER_SYSTEM, caption_prompt(c["claim_text"]), images=_claim_images(s, c),
                  tag={"claim_id": c["claim_id"]}) for c in chosen if s.helper.vision]
        res = await execute(pj + cj, cache, conc, s.run.max_retries, "paraphrase+caption")
        for r in res[: len(pj)]:
            p = (extract_json(r.raw.text) or {}).get("paraphrases") or []
            paraphrases[r.job.tag["claim_id"]] = [str(x) for x in p if str(x).strip()]
        for r in res[len(pj):]:
            captions[r.job.tag["claim_id"]] = str((extract_json(r.raw.text) or {}).get("description") or "")

    cases = []
    for c in chosen:
        cid = c["claim_id"]
        cases += build_cases(c, items[cid], stances.get(cid, {}), paraphrases.get(cid, []), captions.get(cid, ""),
                             s.cases.conditions, s.cases.k, s.cases.seed, s.cases.prompt_variants)
    _write_json(out / "selection.json", [{"claim_id": c["claim_id"], "label": c["label"],
                                          "has_opposing_item": has_target.get(c["claim_id"], False),
                                          "target_eid": targets[c["claim_id"]].eid} for c in chosen])
    _write_json(out / "stances.json", {k: v for k, v in stances.items() if k in targets})
    _write_json(out / "paraphrases.json", {cid: {"original": targets[cid].answer, "paraphrases": p}
                                           for cid, p in paraphrases.items()})
    _write_json(out / "captions.json", captions)
    _write_jsonl(out / "cases.jsonl", (c.model_dump() for c in cases))
    write_manifest(out / "manifest.json", build_manifest(s, {
        "stage": "prepare", "no_helper": no_helper, "n_claims": len(chosen), "n_cases": len(cases),
        "helper": s.helper.model_dump(), "cases_sha256": _sha(out / "cases.jsonl")},
        {s.helper.backend: helper.version()}))
    print(f"wrote {len(cases)} cases -> {out / 'cases.jsonl'}", file=sys.stderr)
    return out / "cases.jsonl"


def _sha(p: Path) -> str:
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest()


async def run_models(s: Settings, run_name: str, model_names: list[str] | None = None,
                     with_images: bool = False, limit: int | None = None,
                     conditions: list[str] | None = None) -> Path:
    from .cases import Case
    cases_path = s.derived_dir / "cases.jsonl"
    if not cases_path.exists():
        raise SystemExit("no cases yet: run `python -m fcr prepare` first")
    cases = [Case.model_validate_json(line) for line in cases_path.read_text().splitlines() if line.strip()]
    if conditions:
        cases = [c for c in cases if c.condition in conditions]
    if limit:
        keep = sorted({c.claim_id for c in cases})[:limit]
        cases = [c for c in cases if c.claim_id in keep]
    models = s.enabled_models(model_names)
    cache = Cache(s.cache_path)
    jobs, versions = [], {}
    for m in models:
        b = make_backend(m.backend, m.model, s.run.timeout_s, args=m.args)
        versions[m.backend] = versions.get(m.backend) or b.version()
        for c in cases:
            imgs = [image_path(s, n) for n in c.images[:MAX_IMAGES]] if with_images else []
            imgs = [p for p in imgs if p.exists()]
            for rep in range(s.run.replicates):
                jobs.append(Job(b, SYSTEM, render_user_prompt(c, c.variant), imgs,
                                salt=f"{c.case_id}|rep{rep}|img{int(with_images)}",
                                tag={"model_name": m.name, "case": c, "replicate": rep}))
    run_dir = ROOT / "runs" / run_name
    write_manifest(run_dir / "manifest.json", build_manifest(s, {
        "stage": "run", "run_name": run_name, "models": [m.model_dump() for m in models],
        "with_images": with_images, "limit": limit, "conditions": conditions, "n_jobs": len(jobs),
        "cases_sha256": _sha(cases_path)}, versions))
    print(f"{len(jobs)} calls ({len(models)} models x {len(cases)} cases x {s.run.replicates} reps)", file=sys.stderr)
    results = await execute(jobs, cache, s.run.concurrency, s.run.max_retries, "run",
                            progress_path=run_dir / "progress.json")
    rows = []
    for r in results:
        c = r.job.tag["case"]
        rows.append({"run": run_name, "model_name": r.job.tag["model_name"], "backend": r.job.backend.name,
                     "model": r.job.backend.model, "case_id": c.case_id, "claim_id": c.claim_id,
                     "condition": c.condition, "variant": c.variant, "replicate": r.job.tag["replicate"],
                     "key": r.key, "cached": r.cached, "latency_s": round(r.latency_s, 2), "error": r.raw.error,
                     "raw_text": r.raw.text, "parsed": parse_response(r.raw.text) if not r.raw.error else None,
                     "meta": r.raw.meta})
    _write_jsonl(run_dir / "responses.jsonl", rows)
    n_err = sum(1 for r in rows if r["error"])
    n_bad = sum(1 for r in rows if not r["error"] and r["parsed"] is None)
    print(f"done: {len(rows)} responses, {n_err} call errors, {n_bad} unparseable -> {run_dir}", file=sys.stderr)
    if n_err:
        errs = {}
        for r in rows:
            if r["error"]:
                errs.setdefault(r["model_name"], r["error"][:200])
        for m, e in errs.items():
            print(f"  first error for {m}: {e}", file=sys.stderr)
    return run_dir


def run(coro):
    return asyncio.run(coro)
