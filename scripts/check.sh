#!/usr/bin/env bash
# Run every check CI runs. Usage: scripts/check.sh
set -euo pipefail
cd "$(dirname "$0")/.."
uv run ruff format --check src tests eval scripts
uv run ruff check src tests eval scripts
uv run mypy
uv run pytest -q
