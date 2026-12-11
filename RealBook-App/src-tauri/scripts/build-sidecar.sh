#!/bin/bash
# Build the RealBook Navigator FastAPI service as a single-file PyInstaller
# sidecar and place it where Tauri's `bundle.externalBin` looks for it.
#
# PyInstaller cannot cross-compile, so this produces the sidecar for the host
# platform only: on macOS it makes the aarch64-apple-darwin binary, and the same
# script on Windows makes the x86_64-pc-windows-msvc one. The target-triple
# suffix is what Tauri requires, and on Windows the file also takes a `.exe`
# extension - after the triple, as `realbook-server-<triple>.exe`.
#
# It must run inside a CLEAN virtualenv holding exactly the runtime packages -
# PyInstaller, PyMuPDF, FastAPI and uvicorn - and nothing else. Building in a
# venv that also sees a developer's whole site-packages drags in unrelated
# libraries the app never imports (torch, pandas, boto3...) and bloats the
# binary. Create it with:
#
#   macOS:   /opt/homebrew/bin/python3 -m venv "$RB_VENV"
#   Windows: python -m venv "$RB_VENV"
# then, either platform, with that venv's own interpreter:
#   Windows: "$RB_VENV/Scripts/python.exe" -m pip install pyinstaller pymupdf fastapi uvicorn numpy onnxruntime
#   macOS:   "$RB_VENV/bin/python"         -m pip install pyinstaller pymupdf fastapi uvicorn numpy onnxruntime
#
# `numpy` and `onnxruntime` are for the solo transcriber: Spotify's Basic Pitch
# (Apache-2.0), run from the 225 KB ONNX model in `solo/`. Nothing else is added.
#
# On Windows this runs under Git Bash, so nothing here is cmd syntax. The paths
# it hands to the native PyInstaller process are converted to Windows form with
# cygpath first, so Git Bash's argument translation has nothing left to rewrite.
set -euo pipefail

# The repository, found from this script's own location (scripts/ -> src-tauri/
# -> RealBook-App/ -> repo root), so the recipe works on any checkout and from
# any working directory.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/../../.." && pwd)"
APP="$REPO/RealBook-App"
LIB="${REALBOOK_LIBRARY_SRC:-$REPO/Library}"
VENV="${RB_VENV:-/private/var/folders/yw/tx9qqfxj45s_30c1whfw6fbm0000gr/T/opencode/rb-build/venv-clean}"
TRIPLE="$(rustc --print host-tuple)"

case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) IS_WINDOWS=1 ;;
  *)                    IS_WINDOWS=0 ;;
esac

# The venv layout differs: console scripts live in Scripts on Windows, bin
# everywhere else, and only Windows has the .exe extension.
if [ "$IS_WINDOWS" = 1 ]; then
  PY="$VENV/Scripts/python.exe"
  EXE=".exe"
else
  PY="$VENV/bin/python"
  EXE=""
fi

# The PyInstaller process is a native (non-MSYS) program. Hand it paths already
# in Windows form so Git Bash's path translation cannot alter them. The cygpath
# check happens here, at the top level, not inside the function: a function body
# runs in a subshell when it is called as $(native ...), where an `exit` would
# only end the subshell and leave the argument empty.
if [ "$IS_WINDOWS" = 1 ]; then
  command -v cygpath >/dev/null 2>&1 || {
    echo "cygpath is missing, so paths cannot be given to PyInstaller in Windows form"; exit 1; }
  native() { cygpath -m "$1"; }
else
  native() { printf '%s' "$1"; }
fi

[ -x "$PY" ] || { echo "no usable venv python at $PY (set RB_VENV)"; exit 1; }
"$PY" -c "import fitz, fastapi, uvicorn, numpy, onnxruntime" || {
  echo "the venv cannot see fitz/fastapi/uvicorn/numpy/onnxruntime; create it with --system-site-packages"; exit 1; }

# The isolation model (the MIT HT-Demucs 6-stem ONNX, 136 MB) is not in git;
# fetch it here so the bundle carries it and the app never downloads at runtime.
"$SCRIPT_DIR/fetch-models.sh"

cd "$APP"
# PyInstaller's own --clean removes the workpath caches; --noconfirm overwrites
# the output, so no manual recursive delete is needed here.

"$PY" -m PyInstaller --noconfirm --clean --onefile \
  --name realbook-server \
  --distpath "$(native "$APP")/build/sidecar-dist" \
  --workpath "$(native "$APP")/build/sidecar-work" \
  --specpath "$(native "$APP")/build" \
  --add-data "$(native "$APP")/static:static" \
  --add-data "$(native "$APP")/coach:coach" \
  --add-data "$(native "$APP")/jam_essentials.json:." \
  --add-data "$(native "$APP")/solo:solo" \
  --add-data "$(native "$LIB")/fingerings:fingerings" \
  --add-data "$(native "$APP")/isolate/models:isolate/models" \
  --paths "$(native "$LIB")" \
  --hidden-import notation \
  --hidden-import convert \
  --hidden-import notation_ai \
  --hidden-import fingering \
  --hidden-import solo.transcribe \
  --hidden-import onnxruntime \
  --hidden-import band \
  --hidden-import songbook \
  --hidden-import chartexport \
  --hidden-import isolate \
  --hidden-import listen \
  --hidden-import remote \
  --hidden-import drills \
  --hidden-import importer \
  --hidden-import coach \
  --collect-binaries pymupdf \
  --collect-data pymupdf \
  --exclude-module torch \
  --exclude-module torchvision \
  --exclude-module torchaudio \
  --exclude-module transformers \
  --exclude-module tensorflow \
  --exclude-module pandas \
  --exclude-module scipy \
  --exclude-module matplotlib \
  --exclude-module sklearn \
  --exclude-module cv2 \
  --exclude-module onnx \
  --exclude-module llama_index \
  --exclude-module pytest \
  --exclude-module IPython \
  --exclude-module tkinter \
  --hidden-import uvicorn.logging \
  --hidden-import uvicorn.loops.auto \
  --hidden-import uvicorn.protocols.http.auto \
  --hidden-import uvicorn.protocols.websockets.auto \
  --hidden-import uvicorn.lifespan.on \
  server.py

OUT="$APP/src-tauri/binaries"
SIDECAR="realbook-server-$TRIPLE$EXE"
mkdir -p "$OUT"
cp "$APP/build/sidecar-dist/realbook-server$EXE" "$OUT/$SIDECAR"
chmod +x "$OUT/$SIDECAR"
echo
echo "sidecar -> $OUT/$SIDECAR"
ls -lh "$OUT/$SIDECAR"
