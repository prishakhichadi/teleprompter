#!/usr/bin/env bash
# Install, smoke-test and uninstall dist/Throughline-Windows-Setup.exe, as a user would.
#
#   bash scripts/smoke_windows_installer.sh
#
# Git Bash on Windows only. Installs for the current user (no admin prompt),
# checks the app and its Start menu shortcut, runs scripts/smoke_app.sh on the
# installed copy, then uninstalls and checks that everything it added is gone.
set -euo pipefail
cd "$(dirname "$0")/.."

SETUP="dist/Throughline-Windows-Setup.exe"
APP_DIR="$(cygpath -u "$LOCALAPPDATA")/Programs/Throughline"
SHORTCUT="$(cygpath -u "$APPDATA")/Microsoft/Windows/Start Menu/Programs/Throughline.lnk"

fail() {
  echo "$1" >&2
  [[ -f dist/install.log ]] && tail -40 dist/install.log >&2
  exit 1
}

"$SETUP" //VERYSILENT //SUPPRESSMSGBOXES //NORESTART "//LOG=dist\\install.log"
[[ -f "$APP_DIR/Throughline.exe" ]] || fail "Not installed to $APP_DIR"
[[ -f "$SHORTCUT" ]] || fail "No Start menu shortcut at $SHORTCUT"
echo "installed to $APP_DIR"

bash scripts/smoke_app.sh "$APP_DIR/Throughline.exe"

# The uninstaller copies itself to a temporary folder and returns at once, so
# wait for its work to show.
"$APP_DIR/unins000.exe" //VERYSILENT //SUPPRESSMSGBOXES //NORESTART
for _ in $(seq 1 60); do
  [[ -e "$APP_DIR/Throughline.exe" || -e "$SHORTCUT" ]] || break
  sleep 1
done
[[ ! -e "$APP_DIR/Throughline.exe" ]] || fail "Uninstall left $APP_DIR/Throughline.exe"
[[ ! -e "$SHORTCUT" ]] || fail "Uninstall left the Start menu shortcut"
echo "installer ok (installed, ran, uninstalled)"
