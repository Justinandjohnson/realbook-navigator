#!/bin/bash
# Build the RealBook Navigator desktop application for the host platform.
#
# Builds the sidecar first (it is embedded by bundle.externalBin), then the
# Tauri app. Produces src-tauri/target/release/bundle/macos/RealBook Navigator.app
# and a .dmg beside it on macOS, and the .msi and NSIS -setup.exe on Windows
# (where tauri.windows.conf.json supplies the bundle targets). PyInstaller and
# Tauri cannot cross-compile, so each platform is built on its own machine; this
# one script is the whole recipe.
set -euo pipefail

# The repository, found from this script's own location (scripts/ -> src-tauri/
# -> RealBook-App/ -> repo root), so the recipe works on any checkout and from
# any working directory.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/../../.." && pwd)"
APP="$REPO/RealBook-App"
TRIPLE="$(rustc --print host-tuple)"

case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) EXE=".exe" ;;
  *)                    EXE="" ;;
esac

cd "$APP"
if [ ! -x "src-tauri/binaries/realbook-server-$TRIPLE$EXE" ]; then
  echo "no sidecar for $TRIPLE yet - building it"
  src-tauri/scripts/build-sidecar.sh
fi

cd "$APP/src-tauri"
tauri build "$@"

echo
echo "built:"
ls -1d "$APP/src-tauri/target/release/bundle/"*/ 2>/dev/null || true
