"""Isolate one instrument out of a mixed recording, clean it up, and hand it to
the transcriber the app already has.

Inference runs on the MIT HT-Demucs 6-stem ONNX export through ``onnxruntime``
and numpy — no PyTorch, no torchaudio, and no third-party source-separation
package. Everything in :mod:`enhance` is our own DSP.

The result is not a new notation path: a cleaned stem is submitted to the
EXISTING ``/api/solo`` transcriber, so the MusicXML, the render and the in-place
editor are the ones that already ship.
"""
from __future__ import annotations

from pathlib import Path

from . import demucs_onnx, enhance

#: The one model this package runs; fetched once by ``fetch-models.sh``.
MODEL_NAME = "htdemucs_6s_fp16weights.onnx"
#: The stems the model produces, in its own order.
STEMS = demucs_onnx.SOURCES
#: The model's fixed sample rate.
SAMPLE_RATE = demucs_onnx.SAMPLE_RATE

__all__ = [
    "demucs_onnx",
    "enhance",
    "MODEL_NAME",
    "STEMS",
    "SAMPLE_RATE",
    "model_path",
    "available",
]


def model_path() -> Path:
    """Where the fetched model lives (gitignored; bundled at build time)."""
    return Path(__file__).resolve().parent / "models" / MODEL_NAME


def available() -> bool:
    """True when the model is on disk and ``onnxruntime`` can be imported.

    There is no fallback: when this is False the route says so in one sentence.
    """
    return demucs_onnx.available(model_path())
