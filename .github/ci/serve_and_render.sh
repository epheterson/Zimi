#!/usr/bin/env bash
# Start an installed headless Zimi with an empty library and render its home
# view, and the ZIMs that ship inside it, in a real browser (render_home.py):
#   .github/ci/serve_and_render.sh <path to the installed zimi>
set -euo pipefail

ZIMI="$1"
PORT="${SMOKE_PORT:-18898}"
WORK=$(mktemp -d)
PID=""
trap 'if [ -n "$PID" ]; then kill "$PID" 2>/dev/null || true; wait "$PID" 2>/dev/null || true; fi; rm -rf "$WORK"' EXIT
mkdir "$WORK/zims" "$WORK/data"

python -c "import playwright" 2>/dev/null || pip install -q playwright
if [ -n "${CI:-}" ]; then python -m playwright install --with-deps --only-shell chromium > /dev/null; fi

# From outside the checkout: the installed package must answer, not this tree.
(cd "$WORK" && ZIMI_TORRENT=0 ZIMI_OFFLINE=1 ZIM_DIR="$WORK/zims" ZIMI_DATA_DIR="$WORK/data" \
  exec "$ZIMI" serve --host 127.0.0.1 --port "$PORT") > "$WORK/log" 2>&1 &
PID=$!
for _ in $(seq 1 60); do
  if curl -sf --max-time 3 "http://127.0.0.1:$PORT/health" > /dev/null; then break; fi
  if ! kill -0 "$PID" 2>/dev/null; then break; fi
  sleep 1
done
python "$(dirname "$0")/render_home.py" "http://127.0.0.1:$PORT" --own-zims || { cat "$WORK/log"; exit 1; }
