# AI Evaluation for Open Source Intelligence (OSINT) in Post-Truth Reality

CLAUDE.md: instructions for Claude Code in this repository.

@AGENTS.md

## Claude Code specifics
- Run Python through the conda env: `conda run -n fcr python -m pytest -q` (or activate `fcr`).
- Before claiming a change works, run the test suite and, for pipeline changes, the mock dry run
  (`FCR_SETTINGS=tests/settings.mock.toml conda run -n fcr python -m fcr all --name mock`).
- Live model runs spend the user's OpenCode Go quota or API credit: ask before launching anything
  larger than a `--limit 2` smoke run.
- Methodology changes (conditions, flags, tau, target selection) must be reflected in `docs/design.md`
  and the README "How" section, because they change what the paper reports.
