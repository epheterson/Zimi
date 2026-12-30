#!/usr/bin/env bash
# Open an installed Zimi.app as a double click does (Launch Services, so
# Gatekeeper has its say) and wait for its home view:
#   .github/ci/smoke_mac.sh <folder>/Zimi.app
set -euo pipefail

APP="$1"
WORK=$(mktemp -d)
LOG="$WORK/out.log"
trap 'pkill -f "$APP/Contents/MacOS/Zimi" 2>/dev/null || true; rm -rf "$WORK"' EXIT
mkdir "$WORK/zims" "$WORK/home"
touch "$LOG" "$WORK/err.log"

if spctl --assess --type execute "$APP" 2>/dev/null; then
  # The person's click on Open in "downloaded from the Internet".
  find "$APP" ! -type l -exec xattr -w com.apple.quarantine "00c1;$(printf '%x' "$(date +%s)");Safari;" {} +
else
  # Signed ad hoc (a pull request): Gatekeeper opens no such download.
  find "$APP" ! -type l -exec xattr -d com.apple.quarantine {} + 2>/dev/null || true
fi

open -n --stdout "$LOG" --stderr "$WORK/err.log" \
  --env ZIMI_DESKTOP_SMOKE=app --env ZIMI_DESKTOP_SMOKE_DWELL=2 --env ZIM_DIR="$WORK/zims" \
  --env HOME="$WORK/home" "$APP"
# The app's own budget is 60 s for the server and 60 s for the view.
for _ in $(seq 1 180); do
  if grep -q "SMOKE:" "$LOG"; then break; fi
  sleep 1
done
echo "--- stdout"; cat "$LOG"
echo "--- stderr"; tail -40 "$WORK/err.log"
if ! grep -q "SMOKE: app rendered" "$LOG"; then
  screencapture -x zimi-mac-smoke.png || true
  echo "::error::the installed Mac app did not render its home view"
  exit 1
fi
echo "The installed app opens and renders its home view"
