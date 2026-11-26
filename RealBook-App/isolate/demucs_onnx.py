"""HT-Demucs 6-stem separation on ONNX Runtime — no PyTorch.

The model is the MIT-licensed ONNX export of Meta AI's HT-Demucs ``htdemucs_6s``
(``StemSplitio/htdemucs-6s-onnx``; architecture and pretrained weights are MIT,
``facebookresearch/demucs``). The chunking and overlap-add follow that repo's
reference ``infer.py`` (MIT); the integration here is ours.

A lead melodic instrument (a horn, a synth lead) lands in the ``other`` stem, so
"remove the band" means keep ``other`` and drop the rest.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

#: Stems the model returns, in its own tensor order.
SOURCES = ("drums", "bass", "other", "vocals", "guitar", "piano")
#: The model's fixed input rate and segment length (7.8 s).
SAMPLE_RATE = 44100
SEGMENT = 343980
N_CHANNELS = 2

_session = None
_session_path = None


def available(model_path: Path) -> bool:
    try:
        import onnxruntime  # noqa: F401
    except Exception:
        return False
    return Path(model_path).exists()


def _session_for(model_path: Path):
    global _session, _session_path
    import onnxruntime as ort

    if _session is None or _session_path != str(model_path):
        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        _session = ort.InferenceSession(
            str(model_path), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        _session_path = str(model_path)
    return _session


def _fade(n: int, overlap: int) -> np.ndarray:
    w = np.ones(n, dtype=np.float32)
    f = np.linspace(0.0, 1.0, overlap, dtype=np.float32)
    w[:overlap] = f
    w[-overlap:] = f[::-1]
    return w


def separate(mix: np.ndarray, sr: int, model_path: Path) -> dict:
    """Separate ``mix`` (shape ``(channels, samples)``) into six stems.

    ``sr`` must be 44 100; resample first. Returns ``{stem: (2, samples) float32}``.
    """
    if sr != SAMPLE_RATE:
        raise ValueError(
            "the separator works at 44 100 Hz - resample the recording first"
        )
    mix = np.asarray(mix, dtype=np.float32)
    if mix.ndim != 2 or mix.shape[0] not in (1, 2):
        raise ValueError("the recording must be mono or stereo")
    if mix.shape[0] == 1:
        mix = np.repeat(mix, 2, axis=0)

    sess = _session_for(model_path)
    total = mix.shape[1]
    overlap = SEGMENT // 4
    stride = SEGMENT - overlap
    n_chunks = max(1, (total + stride - 1) // stride)
    win = _fade(SEGMENT, overlap)

    out = np.zeros((len(SOURCES), N_CHANNELS, total), dtype=np.float32)
    weight = np.zeros(total, dtype=np.float32)
    for i in range(n_chunks):
        a = i * stride
        b = min(a + SEGMENT, total)
        chunk = mix[:, a:b]
        if chunk.shape[1] < SEGMENT:
            chunk = np.pad(chunk, ((0, 0), (0, SEGMENT - chunk.shape[1])))
        x = chunk[None].astype(np.float32, copy=False)
        stems = sess.run(["stems"], {"mix": x})[0][0]  # (6, 2, SEGMENT)
        clen = b - a
        w = win[:clen]
        out[:, :, a:b] += stems[:, :, :clen] * w
        weight[a:b] += w

    out /= np.maximum(weight, 1e-8)
    return {name: out[i] for i, name in enumerate(SOURCES)}
