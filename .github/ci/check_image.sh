#!/usr/bin/env bash
# Run a Docker image as the README says and render its home view:
#   .github/ci/check_image.sh <image, or image@digest>
# A password is set so the page is the library, not the first-run question.
set -euo pipefail

IMAGE="$1"
PORT=18897
NAME="zimi-check-$$"
trap 'docker rm -f "$NAME" > /dev/null 2>&1 || true' EXIT

docker run -d --name "$NAME" -p "127.0.0.1:$PORT:8899" \
  -e ZIMI_MANAGE_PASSWORD=check -e ZIMI_TORRENT=0 -e ZIMI_OFFLINE=1 "$IMAGE" > /dev/null
echo "$IMAGE is $(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$IMAGE")"
for i in $(seq 1 180); do
  if curl -sf --max-time 3 "http://127.0.0.1:$PORT/health"; then echo; break; fi
  if [ "$i" = 180 ]; then docker logs --tail 80 "$NAME"; echo "::error::no answer from the image"; exit 1; fi
  sleep 1
done
docker exec "$NAME" python3 -m zimi doctor --check
python3 -c "import playwright" 2>/dev/null || pip install -q playwright
python3 -m playwright install --with-deps --only-shell chromium > /dev/null
python3 "$(dirname "$0")/render_home.py" "http://127.0.0.1:$PORT" --own-zims || { docker logs --tail 80 "$NAME"; exit 1; }
