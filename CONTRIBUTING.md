# Contributing

Thanks for helping! Bug reports, real-world recordings (with consent) and
fixes are all welcome.

## Setup

```bash
uv sync                    # Python 3.10+; installs dev tools too
uv run pre-commit install
uv run throughline         # run the app
```

Linux needs `libportaudio2` and the usual Qt runtime libraries (see
`.github/workflows/ci.yml`).

## Checks

```bash
./scripts/check.sh                       # format, lint, mypy --strict, tests
uv run python eval/run_eval.py --check   # matching regression gate
```

Every commit must pass both. Tests that need downloaded models are marked
`models` and skipped by default (`-m "not models"`); GUI tests run headless
with `QT_QPA_PLATFORM=offscreen`.

## Changing matching or tracking

1. Run `uv run python eval/run_eval.py --verbose` before and after.
2. If you add a talk, label it in `eval/fixtures/talks/` and keep labels honest.
3. Only update `eval/baseline.json` (`--update-baseline`) when a change is a
   genuine improvement, and say why in the commit.

The audio eval (`eval/run_audio_eval.py`) needs macOS `say` to synthesize
talks (`scripts/synthesize_talks.py`) and downloads the real models.

## Style

- Conventional Commits, imperative subject under 72 characters, a body that
  explains *why*. Keep refactors and behaviour changes in separate commits.
- Domain code stays pure; new adapters implement a Protocol and get a fake.
- Add or update an ADR in `docs/adr/` for decisions with trade-offs.
