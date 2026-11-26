"""The band: a bar-gridded chart plus one of our styles becomes a MIDI file, and the
browser renders it to a WAV the existing player plays.

Public surface:

* ``arrange(grid, style_id, **options)`` -> ``{midi, bars, seconds, ...}``
* ``ArrangeError`` — a plain, user-facing refusal
* ``styles`` — the six styles and their rows
"""

from .arrange import ArrangeError, arrange, validate_grid
from . import styles

__all__ = ["arrange", "ArrangeError", "validate_grid", "styles"]
