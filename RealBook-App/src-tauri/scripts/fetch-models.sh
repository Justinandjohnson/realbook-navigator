#!/bin/bash
# Fetch the one model the isolate package runs, if it is not already here.
#
# The model is the MIT-licensed ONNX export of Meta AI's HT-Demucs
# "htdemucs_6s" (https://huggingface.co/StemSplitio/htdemucs-6s-onnx): the
# architecture and the pretrained weights are MIT (facebookresearch/demucs),
# and the ONNX packaging is MIT too. It runs in onnxruntime + numpy with no
# PyTorch at inference.
#
# The file (136 MB) is NOT committed. Run this once; build-sidecar.sh bundles
# whatever is on disk, and the packaged app never downloads at runtime.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(cd "$SCRIPT_DIR/../.." && pwd)"
DEST="$APP/isolate/models"
NAME="htdemucs_6s_fp16weights.onnx"
URL="https://huggingface.co/StemSplitio/htdemucs-6s-onnx/resolve/main/$NAME"

mkdir -p "$DEST"
if [ -f "$DEST/$NAME" ]; then
  echo "model present: $DEST/$NAME ($(du -h "$DEST/$NAME" | cut -f1))"
  exit 0
fi

echo "fetching $NAME (136 MB) -> $DEST"
curl -fL --retry 3 -o "$DEST/$NAME.part" "$URL"
mv "$DEST/$NAME.part" "$DEST/$NAME"
echo "model -> $DEST/$NAME ($(du -h "$DEST/$NAME" | cut -f1))"
