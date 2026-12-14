#!/usr/bin/env bash
# Package dist/Throughline/ into a Windows installer with Inno Setup.
#
#   bash scripts/build_windows_installer.sh
#
# Run in Git Bash after the PyInstaller build. Writes
# dist/Throughline-Windows-Setup.exe. Needs Inno Setup 6 (installs it with
# Chocolatey when it's missing, as on a fresh CI runner).
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ ! -f dist/Throughline/Throughline.exe ]]; then
  echo "No dist/Throughline/Throughline.exe: build it first with pyinstaller packaging/throughline.spec" >&2
  exit 1
fi

VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -1)"

find_iscc() {
  command -v iscc 2>/dev/null && return
  local dir
  for dir in "${PROGRAMFILES:-}" "${PROGRAMFILES:-} (x86)" "/c/Program Files (x86)" "/c/Program Files"; do
    if [[ -f "$dir/Inno Setup 6/ISCC.exe" ]]; then
      echo "$dir/Inno Setup 6/ISCC.exe"
      return
    fi
  done
  return 1
}

if ! ISCC="$(find_iscc)"; then
  echo "Inno Setup not found; installing it with Chocolatey"
  choco install innosetup --yes --no-progress >/dev/null
  ISCC="$(find_iscc)"
fi

"$ISCC" //Qp "//DAppVersion=$VERSION" packaging/windows/Throughline.iss
ls -l dist/Throughline-Windows-Setup.exe
