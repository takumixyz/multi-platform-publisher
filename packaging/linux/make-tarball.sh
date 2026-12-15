#!/bin/bash
# Package the Linux x64 Flutter release bundle as a relocatable .tar.gz
# with install.sh (.desktop entry + ~/.local/bin symlink) and uninstall.sh.
# Usage: packaging/linux/make-tarball.sh <version>
set -euo pipefail

VERSION="${1:-0.1.3-rc}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
BUNDLE="$ROOT/app/build/linux/x64/release/bundle"
DIST="$ROOT/dist"
PKG_NAME="Multi-Platform-Publisher-$VERSION-linux-x64"
STAGE="$(mktemp -d)/$PKG_NAME"

[ -d "$BUNDLE" ] || { echo "missing $BUNDLE" >&2; exit 1; }
mkdir -p "$DIST" "$STAGE/bundle"
cp -a "$BUNDLE/." "$STAGE/bundle/"
if [ -f "$ROOT/app/linux/app_icon.png" ]; then
  cp "$ROOT/app/linux/app_icon.png" "$STAGE/app_icon.png"
fi
cp "$ROOT/packaging/linux/uninstall.sh" "$STAGE/uninstall.sh"
chmod +x "$STAGE/uninstall.sh" "$STAGE/bundle/multi_platform_publisher"

cat > "$STAGE/install.sh" <<'EOF'
#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APP_ID="com.takumixyz.multiPlatformPublisher"
INSTALL_DIR="$HOME/.local/share/multi-platform-publisher"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/256x256/apps"

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$APPS_DIR" "$ICON_DIR"
rm -rf -- "$INSTALL_DIR"
mkdir -p "$INSTALL_DIR"
cp -a "$HERE/bundle/." "$INSTALL_DIR/"
chmod +x "$INSTALL_DIR/multi_platform_publisher"
ln -sf "$INSTALL_DIR/multi_platform_publisher" "$BIN_DIR/multi-platform-publisher"
if [ -f "$HERE/app_icon.png" ]; then
  cp "$HERE/app_icon.png" "$ICON_DIR/$APP_ID.png"
fi

cat > "$APPS_DIR/$APP_ID.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Multi-Platform Publisher
GenericName=Fama Video Form Filler
Comment=Fill upload forms on 13 platforms; never clicks Publish
Exec=$INSTALL_DIR/multi_platform_publisher
Icon=$APP_ID
Terminal=false
Categories=AudioVideo;Utility;
StartupWMClass=com.takumixyz.multiPlatformPublisher
DESKTOP

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPS_DIR" 2>/dev/null || true
fi
echo "Installed to $INSTALL_DIR (launcher: $BIN_DIR/multi-platform-publisher)"
EOF
chmod +x "$STAGE/install.sh"

tar -C "$(dirname "$STAGE")" -czf "$DIST/$PKG_NAME.tar.gz" "$PKG_NAME"
rm -rf -- "$(dirname "$STAGE")"
echo "wrote $DIST/$PKG_NAME.tar.gz"
