#!/usr/bin/env bash
# Run a finished AppImage as a person does (downloaded, made executable,
# started) until its home view renders, and check that the .zsync beside it
# describes that very file: AppImageUpdate builds the new version from it.
#   .github/ci/check_appimage.sh <Zimi-....AppImage>
set -euo pipefail

APPIMAGE="$1"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

head -c 2000 "$APPIMAGE.zsync" | sed '/^$/q' | tr -d '\r' > "$WORK/zsync" || true
field() { sed -n "s/^$1: //p" "$WORK/zsync" | head -1; }
NAME=$(basename "$APPIMAGE")
SHA=$(sha1sum "$APPIMAGE" | cut -d' ' -f1)
if [ "$(field SHA-1)" != "$SHA" ] || [ "$(field Filename)" != "$NAME" ] || [ "$(field URL)" != "$NAME" ] \
  || [ "$(field Length)" != "$(wc -c < "$APPIMAGE" | tr -d ' ')" ]; then
  echo "::error::$NAME.zsync does not describe $NAME ($SHA)"; grep -a : "$WORK/zsync"; exit 1
fi
echo "the .zsync describes $NAME"

sudo apt-get install -y -qq xvfb libwebkit2gtk-4.1-0 dbus-x11 > /dev/null
cp "$APPIMAGE" "$WORK/$NAME"
chmod +x "$WORK/$NAME"
mkdir "$WORK/zims"
start() {
  STATUS=0
  ZIMI_DESKTOP_SMOKE=app ZIMI_DESKTOP_SMOKE_DWELL=2 ZIM_DIR="$WORK/zims" \
    timeout 180 xvfb-run -a "$WORK/$NAME" 2>&1 | tee "$WORK/out.log" || STATUS=$?
}
start
# A machine without FUSE cannot mount it; the AppImage then says to unpack it.
if grep -qi "fuse" "$WORK/out.log" && ! grep -q "SMOKE:" "$WORK/out.log"; then
  echo "::notice::no FUSE on this runner: the AppImage unpacks itself instead"
  export APPIMAGE_EXTRACT_AND_RUN=1
  start
fi
if ! grep -q "SMOKE: app rendered" "$WORK/out.log"; then
  echo "::error::the AppImage did not render its home view"
  exit 1
fi
if [ "$STATUS" != 0 ]; then echo "::error::the AppImage ended with $STATUS"; exit 1; fi
echo "$NAME starts and renders its home view"
