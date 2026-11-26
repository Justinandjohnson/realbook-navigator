"""Hear the changes of a recording.

Our own chord recogniser, written against numpy alone: no PyTorch, no
downloaded weights, nothing whose licence would have to be checked before it
could ship inside the sidecar. The three modules are one pipeline:

:mod:`listen.spectrum`  a short-time Fourier transform and a harmonic /
                        percussive split (median filtering, our own code)
:mod:`listen.chroma`    a log-frequency chromagram, plus a bass-range chroma
                        used to decide the chord's root
:mod:`listen.chords`    a chord vocabulary, template matching against those
                        chromas, a key estimate, and a Viterbi pass over the
                        bars so the progression is decided as a whole

The honest limit is stated in ``README.md`` and returned with every result: a
dense mix with drums and reverb is the hard case, so the accuracy is modest and
the app's chart editor is the fix loop.
"""

from . import chords, chroma, spectrum

__all__ = ["spectrum", "chroma", "chords"]
