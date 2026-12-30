#!/usr/bin/env bash
# Sign dist/Zimi.app and pack it into its disk image, the same way for a
# release and for a pull request:
#   .github/ci/package_mac.sh <out.dmg> [signing identity]
# Without an identity the app is signed ad hoc: no secret needed, and the seal
# over every file name is as strict, so a disk image that breaks it is caught.
# Wants Sparkle's release in $SPARKLE_DIR (fetch_sparkle.sh) and create-dmg.
set -euo pipefail

OUT="$1"
IDENTITY="${2:--}"
APP=dist/Zimi.app
ENTITLEMENTS=packaging/desktop/Zimi.entitlements

# After PyInstaller: BUNDLE() overwrites dist/Zimi.app.
FRAMEWORKS="$APP/Contents/Frameworks"
SPARKLE="$FRAMEWORKS/Sparkle.framework"
mkdir -p "$FRAMEWORKS"
rm -rf "$SPARKLE"
cp -R "$SPARKLE_DIR/Sparkle.framework" "$FRAMEWORKS/"
# The XPC services are for sandboxed apps, and fail to launch from inside a
# PyInstaller bundle ("updater failed to start").
rm -rf "$SPARKLE/Versions/B/XPCServices"

if [ "$IDENTITY" = "-" ]; then TIMESTAMP=--timestamp=none; else TIMESTAMP=--timestamp; fi
sign() { codesign --force --options runtime --sign "$IDENTITY" "$TIMESTAMP" "$@"; }
export -f sign
export IDENTITY TIMESTAMP

echo "Signing with: $IDENTITY"
# Inside out: Sparkle's nested programs, its framework, every library in the
# bundle (libtorrent and its dylibs too), the executables, then the app.
find "$SPARKLE" -type f \( -name "*.xpc" -o -name "Autoupdate" -o -name "Updater" \) \
  -exec bash -c 'set -e; for f; do sign "$f"; done' _ {} +
sign "$SPARKLE/Versions/Current/Sparkle"
sign "$SPARKLE"
find "$APP" -type f \( -name "*.dylib" -o -name "*.so" -o -name "*.pyd" \) \
  -exec bash -c 'set -e; for f; do sign "$f"; done' _ {} +
# The app, not the helper beside it, carries the entitlement: add-ons load packages it did not sign.
sign --entitlements "$ENTITLEMENTS" "$APP/Contents/MacOS/Zimi"
if [ -f "$APP/Contents/MacOS/zimi-voice" ]; then sign "$APP/Contents/MacOS/zimi-voice"; fi
sign --deep --entitlements "$ENTITLEMENTS" "$APP"
codesign --verify --deep --strict "$APP"
echo "Signed"

rm -f "$OUT"
create-dmg \
  --volname "Zimi" \
  --window-pos 200 120 \
  --window-size 600 400 \
  --icon-size 100 \
  --icon "Zimi.app" 150 185 \
  --app-drop-link 450 185 \
  --no-internet-enable \
  "$OUT" "$APP"
