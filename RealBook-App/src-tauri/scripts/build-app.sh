#!/bin/bash
# Build the RealBook Navigator desktop application for the host platform.
#
# Builds the sidecar first (it is embedded by bundle.externalBin), then the
# Tauri app. Produces src-tauri/target/release/bundle/macos/RealBook Navigator.app
# and a .dmg beside it. PyInstaller and Tauri cannot cross-compile, so each
# platform is built on its own machine; this one script is the whole recipe.
set -euo pipefail

APP="/Users/jjohnson/Jazz/RealBook-App"
TRIPLE="$(rustc --print host-tuple)"

cd "$APP"
if [ ! -x "src-tauri/binaries/realbook-server-$TRIPLE" ]; then
  echo "no sidecar for $TRIPLE yet - building it"
  src-tauri/scripts/build-sidecar.sh
fi

cd "$APP/src-tauri"
tauri build "$@"

echo
echo "built:"
ls -1d "$APP/src-tauri/target/release/bundle/"*/ 2>/dev/null || true
