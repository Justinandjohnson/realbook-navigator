"""Our own style content — six styles, honestly done.

Each style is a small map set, not a recording: a
default tempo, a time signature, a feel (swung eighths or straight), a harmony comp
pattern, a bass line and a drum groove. The engine reads a style and emits MIDI events.

**This is our own content.** Nothing here is copied from iReal Pro's style data, their
MIDI pack files or their arrangement classes; the patterns are ordinary jazz/pop idiom
written to give a credible small band. Six styles you would actually practise to beat a
hundred that sound like a ringtone.

Positions are in beats within the bar. An "eighth after a beat" is placed at the style's
swing fraction, so a swung style delays the off-beat and a straight style does not.
"""

import random

# ------------------------------------------------------------------ GM drum notes
KICK = 36
SNARE = 38
STICK = 37
RIDE = 51
RIDE_BELL = 53
HAT = 42
HAT_PEDAL = 44
HAT_OPEN = 46
CRASH = 49
FLOOR_TOM = 41
LOW_TOM = 45
HI_TOM = 50
SHAKER = 82
MARACAS = 70
TAMBOURINE = 54
CLAVES = 75
LOW_AGOGO = 68
HI_AGOGO = 67
LOW_CONGA = 64
HI_CONGA = 63
WHISTLE = 78
WOODBLOCK = 76

# ------------------------------------------------------------------ the styles
# swing: the fraction of a beat by which an off-beat eighth is delayed (0.5 = straight).
_SWING = 2.0 / 3.0

STYLES = {
    "swing-medium": {
        "name": "Medium Swing", "time": 4, "tempo": 160, "swing": _SWING,
        "feel": "swung", "description": "A relaxed 4/4 swing: ride pattern, walking bass, "
                                        "comping on the off-beats.",
    },
    "swing-up": {
        "name": "Up-Tempo Swing", "time": 4, "tempo": 240, "swing": _SWING,
        "feel": "swung", "description": "A brisk 4/4 swing with a busy ride and a driving "
                                        "walking bass.",
    },
    "ballad": {
        "name": "Ballad", "time": 4, "tempo": 72, "swing": _SWING,
        "feel": "swung", "description": "A slow 4/4 ballad: sparse piano, long bass notes "
                                        "and brushes on the ride.",
    },
    "bossa": {
        "name": "Bossa Nova", "time": 4, "tempo": 140, "swing": 0.5,
        "feel": "straight", "description": "A straight-eighth bossa nova with a two-bar "
                                           "clave groove and a root-fifth bass.",
    },
    "samba": {
        "name": "Samba", "time": 4, "tempo": 180, "swing": 0.5,
        "feel": "straight", "description": "A busy straight-eighth samba with agogo, "
                                           "surdo and a driving bass.",
    },
    "waltz": {
        "name": "Jazz Waltz", "time": 3, "tempo": 150, "swing": _SWING,
        "feel": "swung", "description": "A 3/4 jazz waltz: ride on every beat, bass on 1 "
                                        "and 3, comping in the middle.",
    },
}

DEFAULT_STYLE = "swing-medium"


def style_ids():
    return list(STYLES.keys())


def get(style_id):
    return STYLES.get(style_id)


def style_list():
    """The six styles as plain rows, for the panel and the coach."""
    return [dict(id=sid, name=s["name"], time=s["time"], tempo=s["tempo"],
                 feel=s["feel"], description=s["description"])
            for sid, s in STYLES.items()]


def _e(style, beat, eighth=0):
    """A position in beats: beat + (swing fraction if this is an off-beat eighth)."""
    return beat + (style["swing"] if eighth else 0.0)


# ------------------------------------------------------------------ harmony comp
# Every pattern is a set of hits per bar, in beats. Variation is chosen by the rng so a
# fixed seed reproduces exactly.
_COMP = {
    "swing-medium": [
        [(_e(1, 0)), _e(2, 1), _e(3, 0), _e(4, 1)],
        [(_e(1, 0)), _e(2, 1), _e(3, 1)],
        [(_e(1, 0)), _e(2, 0), _e(4, 1)],
        [_e(1, 1), _e(2, 1), _e(4, 0)],
    ],
    "swing-up": [
        [_e(1, 0), _e(2, 1), _e(3, 1), _e(4, 1)],
        [_e(1, 0), _e(2, 0), _e(3, 1), _e(4, 1)],
        [_e(1, 1), _e(2, 1), _e(3, 1), _e(4, 1)],
    ],
    "ballad": [
        [_e(1, 0), _e(3, 0)],
        [_e(1, 0), _e(3, 0), _e(4, 1)],
        [_e(1, 0), _e(2, 1)],
    ],
    "bossa": [
        [1.0, 1.5, 2.5, 3.5],
        [1.5, 2.5, 3.0, 4.5],
    ],
    "samba": [
        [1.0, 1.75, 2.5, 3.25],
        [1.0, 1.5, 2.75, 3.5],
    ],
    "waltz": [
        [_e(1, 0), _e(2, 0), _e(3, 0)],
        [_e(1, 0), _e(2, 1), _e(3, 0)],
    ],
}

_HARMONY_RANGE = {
    "swing-medium": (55, 79), "swing-up": (57, 81), "ballad": (52, 76),
    "bossa": (55, 79), "samba": (57, 81), "waltz": (55, 79),
}


def harmony_hits(style_id, bar_index, rng):
    patterns = _COMP[style_id]
    if style_id in ("bossa", "samba"):
        return patterns[bar_index % len(patterns)]
    return patterns[rng.randrange(len(patterns))]


def harmony_range(style_id):
    return _HARMONY_RANGE.get(style_id, (55, 79))


# ------------------------------------------------------------------ bass
_BASS = {
    "swing-medium": [(1.0, "bass"), (2.0, 7), (3.0, 4), (4.0, "approach")],
    "swing-up":     [(1.0, "bass"), (2.0, 4), (3.0, 7), (4.0, "approach")],
    "ballad":       [(1.0, "bass"), (3.0, 7)],
    "bossa":        [(1.0, "bass"), (2.5, 7), (3.0, "bass"), (4.5, 7)],
    "samba":        [(1.0, "bass"), (1.5, 7), (2.5, "bass"), (3.5, 7)],
    "waltz":        [(1.0, "bass"), (2.0, 7), (3.0, 4)],
}


def bass_hits(style_id):
    return _BASS[style_id]


# ------------------------------------------------------------------ drums
def _ride_swing(style, ride=RIDE, hat=HAT_PEDAL, kick=False):
    hits = []
    for b in (1, 2, 3, 4):
        hits.append((_e(style, b, 0), ride, 72))
        hits.append((_e(style, b, 1), ride, 58))
    hits.append((2.0, hat, 60))
    hits.append((4.0, hat, 60))
    if kick:
        hits.append((1.0, KICK, 40))
        hits.append((3.0, KICK, 40))
    return hits


def _drums(style_id, style, bar_index, rng, fill):
    beats = style["time"]
    hits = []

    if style_id in ("swing-medium", "swing-up"):
        hits = _ride_swing(style, kick=(style_id == "swing-up"))
        # sparse snare comping, only on an off-beat, only sometimes
        if rng.random() < (0.45 if style_id == "swing-up" else 0.3):
            hits.append((_e(style, rng.choice([2, 4]), 1), SNARE, 54))
        if style_id == "swing-up":
            hits.append((_e(style, 3, 1), KICK, 38))

    elif style_id == "ballad":
        for b in (1, 2, 3, 4):
            hits.append((_e(style, b, 0), RIDE, 52))
            hits.append((_e(style, b, 1), RIDE, 40))
        hits.append((2.0, SNARE, 44))
        hits.append((4.0, SNARE, 44))
        hits.append((1.0, KICK, 34))

    elif style_id == "bossa":
        if bar_index % 2 == 0:
            hits += [(1.0, KICK, 70), (1.5, STICK, 52), (2.0, STICK, 74),
                     (2.5, KICK, 60), (3.5, STICK, 74)]
        else:
            hits += [(1.5, STICK, 74), (2.5, KICK, 60), (3.0, STICK, 74),
                     (4.5, STICK, 74)]
        for i in range(8):
            hits.append((1.0 + i * 0.5, SHAKER, 40 if i % 2 else 48))
        hits.append((4.0, LOW_TOM, 58))

    elif style_id == "samba":
        for i in range(16):
            hits.append((1.0 + i * 0.25, SHAKER, 34 if i % 2 else 44))
        hits += [(1.0, KICK, 84), (2.5, KICK, 76), (3.0, KICK, 70), (4.25, KICK, 72),
                 (1.5, HI_AGOGO, 62), (2.25, LOW_AGOGO, 60), (3.5, HI_AGOGO, 62),
                 (4.0, LOW_AGOGO, 60), (2.0, SNARE, 46), (4.0, SNARE, 50)]

    elif style_id == "waltz":
        for b in (1, 2, 3):
            hits.append((_e(style, b, 0), RIDE, 68))
            hits.append((_e(style, b, 1), RIDE, 54))
        hits.append((2.0, HAT_PEDAL, 58))
        hits.append((3.0, HAT_PEDAL, 58))
        hits.append((1.0, KICK, 36))
        if rng.random() < 0.4:
            hits.append((_e(style, 3, 1), SNARE, 50))

    if fill:
        # fills land only on repeat-end / final bars: a tom run through the last beat(s)
        hits = [h for h in hits if h[0] < beats - 0.5]
        notes = [HI_TOM, LOW_TOM, FLOOR_TOM, SNARE]
        if beats >= 4:
            spots = [3.0, 3.5, 4.0, 4.5]
        else:                                   # 3/4: two 8ths then the downbeat
            spots = [2.0, 2.5, 3.0]
        for i, spell in enumerate(spots):
            hits.append((spell, notes[i % len(notes)], 70 + (i % 3) * 8))
        hits.append((beats + 0.0, CRASH, 92))
    return hits


def drum_hits(style_id, style, bar_index, rng, fill=False):
    return _drums(style_id, style, bar_index, rng, fill)


def click_notes(accent):
    """A count-in click: a high woodblock on the downbeat, a lower one elsewhere."""
    return (WOODBLOCK, 100 if accent else 72)


def make_rng(seed):
    return random.Random(seed)
