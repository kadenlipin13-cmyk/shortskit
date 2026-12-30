#!/bin/bash
# Package, mount read-only, then copy the installed app out of the disk image.
set -euo pipefail
app="ShortsKit Studio.app"
arch="$(uname -m)"
case "$arch" in
  arm64|x86_64) ;;
  *) echo "Unsupported Mac architecture: $arch" >&2; exit 1 ;;
esac
dmg="artifacts/ShortsKit-Studio-0.6.0-macOS-$arch.dmg"
/usr/bin/lipo "dist/$app/Contents/MacOS/ShortsKit Studio" -verify_arch "$arch"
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
