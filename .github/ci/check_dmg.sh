#!/usr/bin/env bash
# Install Zimi from a finished disk image the way a person does, and have
# macOS judge it at each place it lies:
#   .github/ci/check_dmg.sh <Zimi.dmg> <folder to install into> [--notarized]
# The image is marked as downloaded and mounted, the app copied out of it and
# marked too, its signature checked in both places, and with --notarized
# Gatekeeper asked whether it would open it. What was signed is not what is
# downloaded: a file name the disk image writes another way than the seal has
# it makes macOS call the app damaged. smoke_mac.sh then opens it.
set -euo pipefail

DMG="$1"
INTO="$2"
NOTARIZED="${3:-}"
APP="$INTO/Zimi.app"
WORK=$(mktemp -d)
MNT="$WORK/mnt"
# Flag 0x0081 is a fresh download; opening it adds 0x0040 (smoke_mac.sh).
MARK="0081;$(printf '%x' "$(date +%s)");Safari;"

unmount() {
  for _ in 1 2 3 4 5; do hdiutil detach -quiet "$MNT" && return; sleep 2; done
  hdiutil detach -force "$MNT"
}
MOUNTED=
trap 'if [ -n "$MOUNTED" ]; then unmount; fi; rm -rf "$WORK"' EXIT

seal() {
  echo "codesign: $1"
  codesign --verify --deep --strict --verbose=1 "$1"
}

hdiutil verify -quiet "$DMG"
if [ "$NOTARIZED" = "--notarized" ]; then xcrun stapler validate "$DMG"; fi
cp "$DMG" "$WORK/download.dmg"
xattr -w com.apple.quarantine "$MARK" "$WORK/download.dmg"
mkdir "$MNT"
hdiutil attach -quiet -nobrowse -readonly -mountpoint "$MNT" "$WORK/download.dmg"
MOUNTED=1
seal "$MNT/Zimi.app"

mkdir -p "$INTO"
rm -rf "$APP"
ditto "$MNT/Zimi.app" "$APP"
unmount
MOUNTED=
find "$APP" ! -type l -exec xattr -w com.apple.quarantine "$MARK" {} +
seal "$APP"

WANT=$(sed -n 's/^version *= *"\(.*\)"/\1/p' pyproject.toml | head -1)
GOT=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$APP/Contents/Info.plist")
if [ "$GOT" != "$WANT" ]; then echo "::error::the app in the DMG says $GOT, not $WANT"; exit 1; fi

if [ "$NOTARIZED" = "--notarized" ]; then
  spctl --assess --type execute --verbose=4 "$APP"
else
  echo "not notarized: Gatekeeper is not asked"
fi
echo "The app in $(basename "$DMG") installs, and macOS accepts its signature"
