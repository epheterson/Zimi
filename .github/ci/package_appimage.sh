#!/usr/bin/env bash
# Pack dist/Zimi into the AppImage and its .zsync, the same way for a release
# and for a pull request. Moves dist/Zimi away.
#   .github/ci/package_appimage.sh [version]      (the version defaults to pyproject's)
set -euo pipefail

V="${1:-$(sed -n 's/^version *= *"\(.*\)"/\1/p' pyproject.toml | head -1)}"
# Named for the release here, not in the release job: the .zsync that
# appimagetool writes beside the AppImage records the AppImage's file name,
# and AppImageUpdate downloads that name. No "Linux" in it (the AppImage
# catalog's rule: every AppImage is).
APPIMAGE="Zimi-${V//\//-}-x86_64.AppImage"
APPDIR=dist/Zimi.AppDir
TOOL=$(mktemp -d)/appimagetool
TOOL_VERSION=1.9.1
TOOL_SHA256=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0

mv dist/Zimi "$APPDIR"
cp packaging/linux/AppRun "$APPDIR/"
chmod +x "$APPDIR/AppRun"
cp packaging/linux/zimi.desktop "$APPDIR/"
cp zimi/assets/icon.png "$APPDIR/zimi.png"
ln -sf zimi.png "$APPDIR/.DirIcon"

curl -fsSL --retry 5 --retry-all-errors --retry-delay 5 -o "$TOOL" \
  "https://github.com/AppImage/appimagetool/releases/download/$TOOL_VERSION/appimagetool-x86_64.AppImage"
echo "$TOOL_SHA256  $TOOL" | sha256sum -c -
chmod +x "$TOOL"

# The update information embedded with -u sends AppImageUpdate to the newest
# release's .zsync. --appimage-extract-and-run: the tool itself needs no FUSE.
ARCH=x86_64 "$TOOL" --appimage-extract-and-run \
  -u "gh-releases-zsync|epheterson|Zimi|latest|Zimi-*x86_64.AppImage.zsync" \
  "$APPDIR" "$APPIMAGE"
if [ ! -s "$APPIMAGE.zsync" ]; then
  echo "::error::appimagetool wrote no $APPIMAGE.zsync"
  exit 1
fi
