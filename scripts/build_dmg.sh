#!/usr/bin/env bash
# Package dist/Throughline.app into a drag-to-install disk image.
#
#   bash scripts/build_dmg.sh [output.dmg]
#
# Run after the PyInstaller build. macOS only (uses hdiutil). The image holds the
# app and a shortcut to /Applications, so installing is one drag.
set -euo pipefail

# An output path is relative to where the script was called from, so resolve it
# before moving to the repository root.
OUT_ARG=""
if [[ $# -gt 0 ]]; then
  OUT_ARG="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
fi
cd "$(dirname "$0")/.."
APP="dist/Throughline.app"
VERSION="$(/usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' "$APP/Contents/Info.plist")"
OUT="${OUT_ARG:-dist/Throughline-$VERSION-macOS-$(uname -m).dmg}"

if [[ ! -d "$APP" ]]; then
  echo "No $APP: build it first with pyinstaller packaging/throughline.spec" >&2
  exit 1
fi

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
# ditto keeps the bundle's symlinks, extended attributes and ad-hoc signature intact.
ditto "$APP" "$STAGE/Throughline.app"
ln -s /Applications "$STAGE/Applications"

rm -f "$OUT"
hdiutil create -quiet -volname "Throughline $VERSION" -srcfolder "$STAGE" \
  -fs HFS+ -format UDZO -imagekey zlib-level=9 "$OUT"
hdiutil verify -quiet "$OUT"
echo "$OUT ($(du -h "$OUT" | cut -f1))"
