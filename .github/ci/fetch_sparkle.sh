#!/usr/bin/env bash
# Fetch the pinned Sparkle release into a folder: the framework the Mac app
# carries, and bin/sign_update (which gets the private key, so the archive
# must be the one pinned).
#   .github/ci/fetch_sparkle.sh <folder>
set -euo pipefail

DEST="$1"
VERSION=2.8.1
SHA256=5cddb7695674ef7704268f38eccaee80e3accbf19e61c1689efff5b6116d85be

mkdir -p "$DEST"
curl -fsSL --retry 5 --retry-all-errors --retry-delay 5 -o "$DEST/sparkle.tar.xz" \
  "https://github.com/sparkle-project/Sparkle/releases/download/$VERSION/Sparkle-$VERSION.tar.xz"
echo "$SHA256  $DEST/sparkle.tar.xz" | shasum -a 256 -c -
tar -xf "$DEST/sparkle.tar.xz" -C "$DEST"
echo "Sparkle $VERSION in $DEST"
