"""Isolate the saxophone with Demucs htdemucs_6s.

htdemucs_6s splits drums, bass, other, vocals, guitar, piano. There is no sax stem: with piano and
guitar pulled out, a lone horn lands mostly in "other", and sax often leaks into "vocals" because
it is voice-like. So sax = other + vocals unless the band has a singer. Demucs' own docs call the
piano stem weak, so expect some piano bleed in the sax stem on real recordings.
"""
import numpy as np

_MODEL = None

def available():
    try:
        import torch, demucs  # noqa: F401
        return True
    except ImportError:
        return False

def isolate_sax(path, start, length, singer=False):
    """Return (mono float32 audio at 44.1 kHz, sr) for the sax stem of path[start:start+length]."""
    global _MODEL
    import subprocess, torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    if _MODEL is None:
        _MODEL = get_model("htdemucs_6s"); _MODEL.eval()
    sr = _MODEL.samplerate
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", str(path), "-t", f"{length:.3f}",
                          "-vn", "-ac", "2", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    wav = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).T.copy()
    x = torch.from_numpy(wav)[None]
    ref = x.mean(1)
    mu, sd = ref.mean(), ref.std() + 1e-8
    with torch.no_grad():
        out = apply_model(_MODEL, (x - mu) / sd, device="cpu", split=True, overlap=0.25, progress=False)[0] * sd + mu
    src = _MODEL.sources
    stem = out[src.index("other")]
    if not singer:
        stem = stem + out[src.index("vocals")]
    return stem.mean(0).numpy().astype(np.float32), sr
