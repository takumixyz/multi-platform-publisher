#!/bin/bash
# Package the macOS release build as a .dmg (drag to Applications).
# Usage: packaging/macos/make-dmg.sh <version>
# Expects app/build/macos/Build/Products/Release/multi_platform_publisher.app
# The app is ad-hoc signed only; Gatekeeper will ask on first open
# (right-click the app -> Open).
set -euo pipefail

VERSION="${1:-0.1.3}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APP_SRC="$ROOT/app/build/macos/Build/Products/Release/multi_platform_publisher.app"
DIST="$ROOT/dist"
STAGE_ROOT="$(mktemp -d)"
trap 'rm -rf "$STAGE_ROOT"' EXIT
STAGE="$STAGE_ROOT/Multi-Platform Publisher"
APP_NAME="Multi-Platform Publisher.app"

[ -d "$APP_SRC" ] || { echo "missing $APP_SRC" >&2; exit 1; }
mkdir -p "$DIST" "$STAGE"
ditto "$APP_SRC" "$STAGE/$APP_NAME"
codesign --force --deep --sign - "$STAGE/$APP_NAME"
ln -s /Applications "$STAGE/Applications"
# Uninstaller: keeps user data by default (see the script header).
cp "$ROOT/packaging/macos/uninstall.command" "$STAGE/uninstall.command"
chmod +x "$STAGE/uninstall.command"

hdiutil create \
  -volname "Multi-Platform Publisher" \
  -srcfolder "$STAGE" \
  -ov -format UDZO \
  "$DIST/Multi-Platform-Publisher-$VERSION-macos.dmg"

# Portable zip of the same signed app.
ditto -c -k --keepParent "$STAGE/$APP_NAME" \
  "$DIST/Multi-Platform-Publisher-$VERSION-macos.zip"
echo "wrote $DIST/Multi-Platform-Publisher-$VERSION-macos.dmg"
