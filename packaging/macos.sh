#!/bin/bash
# Package, mount read-only, then copy the installed app out of the disk image.
set -euo pipefail
app="ShortsKit Studio.app"
dmg="artifacts/ShortsKit-Studio-0.3.0-macOS-arm64.dmg"
[[ "$(uname -m)" == arm64 ]]
mkdir -p artifacts
stage="$(mktemp -d)"
mkdir "$stage/image" "$stage/mount"
ditto "dist/$app" "$stage/image/$app"
ln -s /Applications "$stage/image/Applications"
hdiutil create -volname "ShortsKit Studio" -srcfolder "$stage/image" -ov -format UDZO "$dmg"
hdiutil attach -nobrowse -readonly -mountpoint "$stage/mount" "$dmg"
trap 'hdiutil detach "$stage/mount"' EXIT
ditto "$stage/mount/$app" "$1/$app"
codesign --verify --deep --strict "$1/$app"
