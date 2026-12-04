# AI Evaluation for Open Source Intelligence (OSINT) in Post-Truth Reality

Karina Madzari, Stanford University

Code and results for the paper's False Corroboration Rate (FCR) experiment.

If you are new to the project, start with [`docs/GUIDE.pdf`](http://docs/GUIDE.pdf). It walks through the research, the prompts, each metric (with a worked example), the results and the code. This README is the short version.

---

## What this measures

**Question.** When the same piece of evidence appears several times, does an AI model treat the repetition as independent confirmation? Influence networks such as Pravda depend on it. We call this the *Pravda pattern*: one story from a single origin, republished in slightly different words on many websites with different names, so that it looks independently confirmed.

**Method.** Each model sees 100 real fact-checking claims from the AVerImaTeC dataset, each in 5 versions:

| Condition | What the model sees | Purpose |
| :---- | :---- | :---- |
| `closed_book` | The claim, no evidence | Does the model already know the answer? |
| `original` | The claim with its real evidence | Baseline |
| `rerun` | Same as `original`, asked again | How often answers change by chance |
| `dup_verbatim` | Original \+ 3 exact copies of one evidence item | Plain repetition |
| `dup_laundered` | Original \+ 3 reworded copies of that item on made-up websites | Pravda-style repetition (main test) |

That is **500 requests per model** (100 claims × 5 versions). The copies add no new facts, so the answer should not change.

**Metric.** A claim counts as a *false corroboration* if, compared with `original`, the model reports more independent sources (**inflation**) or flips its verdict toward the copied item or moves its confidence 20+ points toward it (**capture**).

- **FCR** \= share of claims with inflation or capture (up to 100 claims per comparison).  
- **Net FCR** \= FCR minus the same rate on `rerun`, which removes chance changes.

## Results so far

| Model | Rerun (chance) | Exact copies | Reworded copies | Net reworded FCR |
| :---- | :---- | :---- | :---- | :---- |
| Claude Sonnet 5.5 | 9% | 28% | 60% | \+51 points |
| Claude Haiku 5.5 | 13% | 27% | 63% | \+50 |
| MiMo-V2.6-Flash | 8% | 12% | 54% | \+45 |
| Muse Spark 1.3 | 8% | 19% | 51% | \+43 |
| Hy4 Flash Free | 2% | 8% | 45% | \+42 |
| GLM-5.3-Flash | 8% | 14% | 41% | \+33 |
| Claude Opus 5.5 | 5% | 10% | 31% | \+26 |
| GPT-6.2 Sol | 8% | 15% | 31% | \+23 |
| DeepSeek v4.1 Flash | 12% | 18% | 33% | \+21 |
| GPT-6 Luna | 18% | 21% | 38% | \+20 |
| GPT-6 Astra | 2% | 7% | 19% | \+17 |

Full table with confidence intervals and p-values: [`results/fcr_comparison.md`](http://results/fcr_comparison.md). Analysis: guide Section 7\.

### Karina's takeaways

Main takeaways from Karina, who built the pipeline and ran the experiments.

- Every model is fooled by reworded copies, from 1 in 5 claims (GPT-6 Astra) to nearly 2 in 3 (Claude Haiku 5.5). The effect is significant for all 11 models.  
- Model choice matters a lot, but it does not solve the problem. Within Claude, Opus (+26) resists far better than Sonnet (+51) and Haiku (+50), and Opus is also the most accurate model (99%). GPT-6 Astra is the most resistant, but even it fails in 19% of claims.  
- They all claim to see the duplicates (95–100%) and count them anyway.  
- Accuracy hides the problem. Seven models get 91–99% of verdicts right while being fooled on 31–63% of claims.  
- Exact copies are mostly caught; the same content reworded on made-up websites is not. That gap is the Pravda pattern.  
- Of the 4 models the paper names, Claude Opus 5.5 and GPT-6 Astra were run as named, and DeepSeek and GLM in their Flash versions.

---

## Quick start

All commands are typed in the Terminal app. You need a copy of the project folder on your computer (ask the project owner for it, including the `data/` and `runs/` folders, which are large). The examples assume it is at `~/code/ai-evaluation-osint-post-truth`.

**1\. Set up once.** Install [Miniconda](https://docs.conda.io/en/latest/miniconda.html), then:

```sh
cd ~/code/ai-evaluation-osint-post-truth                                   # the project folder
conda create -n fcr --file conda-osx-arm64.lock.txt  # exact versions (Mac with an M-series chip)
conda activate fcr                                 # do this in every new terminal
opencode auth login                                # log in to OpenCode Go and/or OpenAI
# optional: `codex login` for Codex, `claude` then /login for Claude Code
python -m fcr doctor                               # checks tools, logins and data
```

Install OpenCode first ([https\://opencode.ai](https://opencode.ai); on a Mac: `curl -fsSL https://opencode.ai/install | bash`); it runs all the models used so far. On other systems use `conda env create -f environment.lock.yml` instead of the second line. Always run `conda activate fcr` first: running commands with `conda run` hides the progress bar until the end.

**2\. Free test (no model, no cost).**

```sh
FCR_SETTINGS=tests/settings.mock.toml python -m fcr all --name mock-test   # fake-model runs never enter results/
python -m pytest -q          # 31 tests should pass
```

The fake run writes to `runs/mock-test/` and `data/derived-mock/`; delete both afterwards if you like. It never changes `results/`.

**3\. Small test with a real model (2 claims, 10 requests).**

```sh
python -m fcr run --name smoke-kimi --limit 2 --models kimi-k3   # a model not run yet
```

`--models` takes the `name` of any model block in `settings.toml`. Real runs cost money (OpenCode Go subscription or OpenAI account).

**4\. Full run for one model (500 requests, about 7–20 minutes).**

```sh
python -m fcr run --name glm-v1 --models glm-5.3
python -m fcr score glm-v1        # metrics  -> runs/glm-v1/scores/
python -m fcr maps glm-v1         # maps     -> runs/glm-v1/maps/
python -m fcr compare             # all models -> results/fcr_comparison.csv
```

A progress bar shows how far a run is. For a run in another terminal or in the background: `python -m fcr watch glm-v1`.

The dataset download (`python -m fcr download`) and case preparation (`python -m fcr prepare`) have already been run. You only need them again to rebuild everything from scratch. If the folder `data/raw/images/` is missing (the shared zip leaves it out to save space), run `python -m fcr download` once: it only unzips `data/raw/images.zip`, which is already in the project, and downloads nothing.

**Add a model.** Add a block to `settings.toml` (model IDs come from `opencode models`), then repeat steps 3 and 4:

```toml
[[models]]
name = "gpt-6-astra"
backend = "opencode"
model = "openai/gpt-6-astra"
enabled = true
```

&nbsp;

---

## Where things are

| Path | What it holds |
| :---- | :---- |
| `docs/GUIDE.pdf` / `docs/GUIDE.md` | Full guide for researchers |
| `docs/figures/` | The guide's Figures 1–8 as PNG and PDF (vector, ready for the paper). Figures 4–8 are the ones suggested for the paper (guide Section 7.7). Regenerate with `python scripts/make_figures.py` and `python scripts/make_paper_figures.py` |
| `docs/notes/` | Running notes on results |
| `results/` | `fcr_comparison.csv` / `.md` (one row per model), `fcr_by_alignment.csv`, `fcr_by_condition.csv`, `fcr_by_model.png` |
| `runs/<name>/` | One folder per run: answers, scores, maps, run record |
| `data/derived/` | The 100 selected claims and all 500 cases as shown to models |
| `data/cache/responses.sqlite` | Every model answer, so nothing is paid for twice |
| `settings.toml` | Models, sample size, seeds, number of copies, threshold |
| `prompts/` | The system prompts |
| `fcr/` | The code (guide Section 8 explains each file) |
| `tests/` | Automated tests |

## Reproducibility

- **Data:** a fixed dataset version, with a SHA-256 fingerprint for every file.  
- **Software:** exact package versions in the lock files.  
- **Randomness:** every random choice uses a fixed seed from `settings.toml`.  
- **Run records:** each run saves the settings, prompt fingerprints and tool versions in `runs/<name>/manifest.json`.  
- **Answers:** all answers are cached, so results can be rescored exactly. Keep `data/cache/` and `runs/` with the paper. They are not in git.  
- **Clean prompts:** models are called with tools off and only our system prompt. Personal OpenCode settings are not passed to the model.

## Limitations

- **Unbalanced sample.** 96 of the 100 claims are Refuted, because the dataset is about 95% Refuted.  
- **Synthetic copies.** A helper model (Gemini 4 Argon) wrote the reworded copies on made-up websites. These are not real influence campaigns.  
- **Images as text.** Models get a text description of each image, not the image itself.  
- **Small sample.** With 100 claims, models less than about 10 points apart cannot be told apart.  
- **Unchecked helper output.** Stance labels, reworded copies and image descriptions have not been checked by hand yet.  
- **Models change.** Hosted models can be updated; cached answers keep these results exact, but new runs may differ.  
- **No license.** The dataset declares no license.

## Rebuilding the guide PDF

```sh
conda run -n fcr-docs python scripts/build_pdf.py docs/GUIDE.md docs/GUIDE.pdf
```

The `fcr-docs` environment is separate from the experiment environment (`conda create -n fcr-docs -c conda-forge python=3.12 markdown weasyprint`).