#!/bin/bash
# Build the RealBook Navigator FastAPI service as a single-file PyInstaller
# sidecar and place it where Tauri's `bundle.externalBin` looks for it.
#
# PyInstaller cannot cross-compile, so this produces the sidecar for the host
# platform only: on macOS it makes the aarch64-apple-darwin binary, and the same
# script on Windows makes the x86_64-pc-windows-msvc one. The target-triple
# suffix is what Tauri requires.
#
# It must run inside a CLEAN virtualenv holding exactly the runtime packages -
# PyInstaller, PyMuPDF, FastAPI and uvicorn - and nothing else. Building in a
# venv that also sees a developer's whole site-packages drags in unrelated
# libraries the app never imports (torch, pandas, boto3...) and bloats the
# binary. Create it with:
#
#   /opt/homebrew/bin/python3 -m venv "$RB_VENV"
#   "$RB_VENV/bin/python" -m pip install pyinstaller pymupdf fastapi uvicorn numpy onnxruntime
#
# `numpy` and `onnxruntime` are for the solo transcriber: Spotify's Basic Pitch
# (Apache-2.0), run from the 225 KB ONNX model in `solo/`. Nothing else is added.
set -euo pipefail

APP="/Users/jjohnson/Jazz/RealBook-App"
VENV="${RB_VENV:-/private/var/folders/yw/tx9qqfxj45s_30c1whfw6fbm0000gr/T/opencode/rb-build/venv-clean}"
LIB="${REALBOOK_LIBRARY_SRC:-/Users/jjohnson/Jazz/Library}"
TRIPLE="$(rustc --print host-tuple)"

PY="$VENV/bin/python"
[ -x "$PY" ] || { echo "no usable venv python at $PY (set RB_VENV)"; exit 1; }
"$PY" -c "import fitz, fastapi, uvicorn, numpy, onnxruntime" || {
  echo "the venv cannot see fitz/fastapi/uvicorn/numpy/onnxruntime; create it with --system-site-packages"; exit 1; }

cd "$APP"
# PyInstaller's own --clean removes the workpath caches; --noconfirm overwrites
# the output, so no manual recursive delete is needed here.

"$PY" -m PyInstaller --noconfirm --clean --onefile \
  --name realbook-server \
  --distpath "$APP/build/sidecar-dist" \
  --workpath "$APP/build/sidecar-work" \
  --specpath "$APP/build" \
  --add-data "$APP/static:static" \
  --add-data "$APP/coach:coach" \
  --add-data "$APP/solo:solo" \
  --add-data "$LIB/fingerings:fingerings" \
  --paths "$LIB" \
  --hidden-import notation \
  --hidden-import convert \
  --hidden-import notation_ai \
  --hidden-import fingering \
  --hidden-import transcribe \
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
mkdir -p "$OUT"
cp "$APP/build/sidecar-dist/realbook-server" "$OUT/realbook-server-$TRIPLE"
chmod +x "$OUT/realbook-server-$TRIPLE"
echo
echo "sidecar -> $OUT/realbook-server-$TRIPLE"
ls -lh "$OUT/realbook-server-$TRIPLE"
