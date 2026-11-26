"""The band track for a tune, when one exists - never a substitute for one.

The app ships no audio. A band track for a tune is a file another part of the
app renders (the band slot) or the player supplies; this module finds it and
nothing else. When there is no band track it says so plainly: it never returns
an empty file, a silent stub or a synthesised stand-in.
"""
from __future__ import annotations

from pathlib import Path

AUDIO_EXT = ("wav", "m4a", "mp3", "aac", "ogg")

# The folder name matches the band-playback change's data root
# (`REALBOOK_BAND`, default `<side>/band_tracks`) so the two meet cleanly: a band
# track written there by that change is the file this export serves.
DEFAULT_FOLDER = "band_tracks"


class NoBandTrack(FileNotFoundError):
    """There is no rendered band track for that tune."""


def safe_name(tune):
    """A filename for a tune that cannot climb out of the band folder."""
    import re
    name = re.sub(r"[^A-Za-z0-9 ._-]", "_", str(tune or "")).strip()
    name = name.replace("/", "_").replace("\\", "_").lstrip(".")
    name = re.sub(r"\s+", " ", name)
    if not name or name in (".", ".."):
        raise NoBandTrack("that tune has no usable name")
    return name[:120]


def find(band_dir, tune):
    """The band track for ``tune`` in ``band_dir``, or raise NoBandTrack."""
    if not band_dir:
        raise NoBandTrack("there is no band folder configured")
    base = Path(band_dir)
    if not base.is_dir():
        raise NoBandTrack("there is no band folder for this app yet")
    stem = safe_name(tune)
    for ext in AUDIO_EXT:
        p = base / (stem + "." + ext)
        try:
            if p.is_file() and p.stat().st_size > 0:
                return p
        except OSError:
            continue
    raise NoBandTrack("no band track has been rendered for %r yet" % tune)


def content_type(path):
    """The file's own content type, from its extension."""
    ext = Path(path).suffix.lower().lstrip(".")
    return {
        "wav": "audio/wav", "m4a": "audio/mp4", "mp3": "audio/mpeg",
        "aac": "audio/aac", "ogg": "audio/ogg",
    }.get(ext, "application/octet-stream")
