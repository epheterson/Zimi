#!/usr/bin/env bash
# Install the finished PyPI files as `pip install` does, each in a bare venv
# with nothing else, and use them:
#   .github/ci/check_pypi.sh zimi <dist folder>       the web app, home view rendered
#   .github/ci/check_pypi.sh zimi-mcp <dist folder>   the MCP server, driven over stdio
# The wheel and the source archive both: pip takes the second where it must.
set -euo pipefail

PACKAGE="$1"
DIST=$(cd "$2" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
export ZIMI_TORRENT=0 ZIMI_OFFLINE=1

pip install -q twine
twine check --strict "$DIST"/*
WANT=$(sed -n 's/^version *= *"\(.*\)"/\1/p' "$ROOT/pyproject.toml" | head -1)

for file in "$DIST/${PACKAGE//-/_}-$WANT-py3-none-any.whl" "$DIST/${PACKAGE//-/_}-$WANT.tar.gz"; do
  echo "── $(basename "$file")"
  venv="$WORK/$(basename "$file")"
  python -m venv "$venv"
  "$venv/bin/pip" install -q "$file"
  if [ "$PACKAGE" = zimi-mcp ]; then
    "$venv/bin/python" "$ROOT/packaging/zimi-mcp/smoke.py" "$venv/bin/zimi-mcp" --check-excluded
  else
    # Every optional feature declared bundled is there, or can set itself up
    # here (#113: voices worked in Docker and offered nothing to a pip user).
    mkdir -p "$WORK/zims"
    "$venv/bin/zimi" doctor --check --zim-dir "$WORK/zims"
    "$HERE/serve_and_render.sh" "$venv/bin/zimi"
  fi
done
echo "$PACKAGE $WANT installs from both files and runs"
