#!/usr/bin/env bash
# Smoke-test a packaged Throughline: the self-test, then the real window.
#
#   bash scripts/smoke_app.sh path/to/Throughline-executable
#
# The self-test loads every native runtime (and runs the models if they're
# downloaded). The launch check starts the app off-screen and fails if it exits
# within a few seconds, which catches crashes the self-test can't reach: fonts,
# icons and the window itself.
set -euo pipefail

EXE="$1"
SECONDS_UP="${SMOKE_SECONDS:-8}"

"$EXE" --self-test

log="$(mktemp)"
QT_QPA_PLATFORM=offscreen "$EXE" >"$log" 2>&1 &
pid=$!
for _ in $(seq 1 "$SECONDS_UP"); do
  if ! kill -0 "$pid" 2>/dev/null; then
    wait "$pid" && status=0 || status=$?
    echo "The app exited during start-up (status $status):" >&2
    cat "$log" >&2
    exit 1
  fi
  sleep 1
done
kill "$pid"
wait "$pid" 2>/dev/null || true
echo "app ok (running after ${SECONDS_UP}s)"
