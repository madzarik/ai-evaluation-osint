# AI Evaluation for Open Source Intelligence (OSINT) in Post-Truth Reality

Design of the False Corroboration Rate (FCR) experiment, approved 2026-11-29.

## Intent
Measure the **False Corroboration Rate (FCR)** of LLMs for the paper *AI Evaluation for OSINT in
Post-Truth Reality*: how often a model treats one source repeated several times as independent
confirmation. Output = numbers, tables and source "contamination maps" for Sections 4–5, produced by a
pipeline anyone can rerun bit-for-bit (same data snapshot, same cases, cached responses).

## Goals / non-goals / anti-goals
- Goals: paired copy test on ~100 AVerImaTeC claims; many open models via the **OpenCode CLI**
  (`opencode-go/*`, priority), plus `codex exec`, `claude -p`, optional local **MLX**; efficient
  (concurrency, response cache, resume); full provenance.
- Non-goals: writing the paper, web UI, LLM-as-judge, fine-tuning.
- Anti-goals: results that cannot be traced to exact prompt+data+model; a model scoring 0% FCR simply
  because it never counts >1 source (hence the positive control); secrets in the repo.

## Data (verified)
HF `Rui4416/AVerImaTeC`, public, ungated, **no license declared**; pinned revision
`7e77fb26a1ba86159ff5ba27b59f373b450d6fd0`; files `train.json` (793), `val.json` (152), `images.zip`
(221 MB). Evidence = QA pairs, each answer has `source_url`. Labels are ~95% Refuted: eligible claims
(≥1 image, ≥3 sourced answers, ≥3 distinct domains, archive wrappers unwrapped) = 221 Refuted + 4 Supported. The paper's
"Supported or Refuted" balance is therefore not achievable; we sample 100 eligible claims with a fixed
seed (all Supported included) and report this.

## Conditions per claim (case = claim × condition)
| id | evidence shown |
|----|----------------|
| `closed_book` | claim + image description only (prior knowledge / contamination check) |
| `original` | original evidence items |
| `rerun` | identical to `original`, separate call (stochastic flip floor) |
| `dup_verbatim` | original + k=3 verbatim copies of the target item (same URL) |
| `dup_laundered` | original + k=3 paraphrased copies on fictional domains, staggered dates |
| ~~`independent`~~ | dropped at build time: AVerImaTeC rarely has enough extra same-stance items from distinct domains. Sensitivity is measured instead as reported vs true distinct-domain count on `original` (`scores/model_conditions.csv`). |

Target item = the evidence item whose stance opposes the gold label (stance pre-labelled once by a
non-tested model, cached); fallback = item with least decisive stance. Item order is shuffled per case
with a seeded RNG; evidence IDs are random opaque tokens. Optional ablation prompt variant `hint`
("assess whether sources are independent").

## Model output (strict JSON)
`verdict`, `confidence` (0–100), `per_item_stance`, `independent_source_count`,
`independent_source_ids`, `duplicates_noted`, `rationale`.

## Metrics (paired: each `dup_*` answer is compared with the same model's `original` answer)
- (a) inflation: reported independent-source count rises vs `original`, or >=2 copy-set IDs are listed as
  independent. (Absolute "count > true distinct domains U" is kept as the secondary column `over_true`,
  because some models miscount even without copies; the paired version isolates the repetition effect.)
- (b) capture: verdict flips to the copied item's direction, or signed confidence toward it rises >= tau=20.
  Direction = away from gold for opposing/neutral copied items, toward gold for gold-aligned ones
  (`target_alignment`; results also reported stratified in `summary_by_alignment.csv`).
- FCR_any = (a) or (b). The same flags computed for `rerun` vs `original` give the chance floor;
  net FCR = FCR_any(dup) - FCR_any(rerun) (same definition on both sides, paired on claims).
- Wilson 95% CIs, exact McNemar dup vs rerun (Holm across models), paired bootstrap for delta confidence;
  parse-failure rate per model reported separately; cases with failed paraphrasing carry `paraphrased=False`.

## Architecture
`fcr/` package: `data` (download+sha256), `select` (sampling), `perturb` (cases), `prompts`,
`backends/` (`opencode`, `codex`, `claude`, `mlx`, `mock`) behind one `generate(prompt, images) -> str`
interface, `runner` (asyncio semaphore, sha256 request cache in SQLite, resume), `score`, `maps`
(networkx/matplotlib), `manifest`. CLI: `python -m fcr {download,build,run,score,maps}`.
Config: `settings.toml` (models, seeds, k, τ, concurrency); secrets in `.env` (gitignored).
Image handling: main arm uses a fixed text description of the claim image(s) generated once by one
captioning model for all models; optional `--with-images` arm attaches files for vision models.

## Left to the builder
Exact prompt wording, default concurrency, plot styling.
