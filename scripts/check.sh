#!/usr/bin/env bash
# Run every check CI runs. Usage: scripts/check.sh
set -euo pipefail
cd "$(dirname "$0")/.."
uv run ruff format --check src tests eval scripts
uv run ruff check src tests eval scripts
# CI type-checks on Linux, macOS and Windows, and mypy skips code for other
# platforms, so check as each of them here too.
for platform in linux darwin win32; do
  uv run mypy --platform "$platform"
done
uv run pytest -q
