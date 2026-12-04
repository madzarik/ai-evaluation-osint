# AI Evaluation for Open Source Intelligence (OSINT) in Post-Truth Reality

AGENTS.md: guidance for coding agents. Repository for the paper by Karina Madzari (Stanford University); it runs the False Corroboration Rate (FCR) experiment.

For Codex, OpenCode, Claude Code and pi working in this repository.

## What this project is
A reproducible evaluation harness that measures the **False Corroboration Rate (FCR)** of LLMs: how
often a model treats one evidence item repeated k times (verbatim, or reworded on fictional domains)
as independent confirmation. Data: AVerImaTeC (image-text fact-checks), pinned HF revision. Results
feed a Stanford policy paper; read `docs/design.md` before changing methodology.

## Commands
```bash
conda activate fcr                       # env: environment.lock.yml / conda-osx-arm64.lock.txt
python -m pytest -q                      # full test suite (must stay green)
python -m fcr doctor                     # check CLIs, logins, data hashes
FCR_SETTINGS=tests/settings.mock.toml python -m fcr all --name mock   # free end-to-end dry run
python -m fcr {download,prepare,run,score,maps,all}
```

## Pipeline and invariants (do not break)
1. `download` → `data/raw/` + `SHA256SUMS`. Never edit raw data.
2. `prepare` → `data/derived/cases.jsonl`. Helper model labels stances, writes paraphrases, captions.
3. `run` → `runs/<name>/responses.jsonl` + `manifest.json`.
4. `score` / `maps` → `runs/<name>/scores/`, `runs/<name>/maps/`.

Invariants:
- **Pairing**: all conditions of a claim show the original items in the same order with the same
  opaque IDs; `dup_*` only *inserts* copies. Tests in `tests/test_cases.py` guard this.
- **Determinism**: every random choice derives from seeds in `settings.toml` via `cases._rng`.
- **Cache key** = sha256 of the full request (backend, model, agent, args, system, user, image hashes,
  params, salt). Changing any prompt text intentionally invalidates the cache. Never cache errors.
- **No LLM judge**: scoring is mechanical (`fcr/parse.py`, `fcr/score.py`).
- **Clean context**: OpenCode runs through an isolated `opencode serve` (`fcr/backends/opencode.py`:
  `XDG_CONFIG_HOME` and `PWD` point at `~/.cache/fcr/opencode-runtime`). Do not run model calls from
  the project directory: this file would leak into the evaluated model's context.
- The helper model must not be one of the evaluated models.

## Where things live
- Settings/models/seeds: `settings.toml`; secrets: `.env` (gitignored; template `.env.example`).
- Prompts: `prompts/system.md` (evaluated models), `prompts/helper_system.md`, templates in `fcr/prompts.py`.
- Add a backend: subclass `fcr.backends.base.Backend`, implement `async generate(system, user, images) -> Raw`,
  register in `fcr/backends/__init__.py`, add a `[[models]]` entry.
- Design decisions: `docs/design.md`. Full guide for people: `docs/GUIDE.md` / `docs/GUIDE.pdf`.

## Conventions
- Python 3.12, type hints, pydantic models, small focused modules; tests with pytest (async via pytest-asyncio).
- Write the failing test first for scoring/case-building changes.
- If you add a dependency, update `environment.yml` and re-export both lock files:
  `conda env export -n fcr --no-builds | grep -v '^prefix:' > environment.lock.yml` and
  `conda list -n fcr --explicit > conda-osx-arm64.lock.txt`.
- Commits: one line, English, natural language, ≤20 words, no `:` prefixes, no AI attribution; ask
  the user to approve the exact message first. Any GitHub write action needs explicit approval.

## Cost and quota
OpenCode Go has usage caps (20%/5h, 50%/week of the monthly allowance). Use `--limit 2` smoke runs before
full runs; full run ≈ models × 100 claims × 5 conditions calls. Cached calls are free.
