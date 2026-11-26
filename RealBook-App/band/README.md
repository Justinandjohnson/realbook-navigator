# `band/` — the arrangement engine

Turns a **bar-gridded chart** plus one of our **own styles** into a **Standard MIDI
File**, together with an **exact, computed bar map**. It is the P3 half of the
iReal-pro plan; the browser renders its MIDI to a WAV with a vendored synth (P4).

```python
from band import arrange
res = arrange(grid, "swing-medium", tempo=160, count_in=1, seed=0)
res["midi"]     # bytes — a format-1 SMF at 480 ticks per quarter
res["bars"]     # [{"t": seconds, "i": bar, "chorus": c}, ...] — computed, not tapped
res["seconds"]  # the track's length
```

## The interface it is written against

The input is the **`songbook` bar-gridded model as a plain dict** — this package does
**not** import or require any `songbook` code, and is tested with a fixture grid in
`eval/band_fixtures.py`:

```text
chart = {key, minor, style, tempo, time, sections[], bars[]}
bar   = {section, cells[], repeat, ending, final, rehearsal}
cell  = {beat, chord}            # beat is 1-based within the bar
```

## Files

| File | What it is |
|---|---|
| `midi.py` | a minimal Standard MIDI File writer (no third-party MIDI library) |
| `chords.py` | chord token → root + intervals + slash bass; voicing to MIDI pitches |
| `styles.py` | **our own** content: six styles and their harmony/bass/drum maps |
| `arrange.py` | the engine: grid + style + options → MIDI bytes + computed bar map |
| `__init__.py` | the public surface (`arrange`, `ArrangeError`, `styles`) |

## The six styles

`swing-medium`, `swing-up`, `ballad`, `bossa`, `samba`, `waltz` — each with its own
tempo, time signature, feel (swung or straight) and rhythm/groove/voicing maps.
Six styles you would actually practise to beat a hundred that sound like a ringtone.

## The parts

Harmony (channel 1, acoustic grand), bass (channel 2, acoustic bass), drums (channel 10)
and click (channel 7, woodblock — the count-in) on separate MIDI tracks, plus a
conductor track carrying the tempo map, time and key signature and the A4 master tuning.

## Options (P5 — practice baked into the track)

| Option | Range | Effect |
|---|---|---|
| `tempo` | 20–400 BPM | the base tempo (else the chart's, else the style's) |
| `choruses` | 1–24 | render the form this many times |
| `transpose_per_chorus` | −11…11 | each chorus up that many semitones |
| `tempo_increase` | 0–20 BPM | each chorus this many BPM faster |
| `mute_bass`, `mute_drums` | bool | drop those parts (the mix panel) |
| `count_in` | 0, 1, 2 | bars of click before bar 1 (never counted as a tune bar) |
| `a4` | 415–466 Hz | written as GM coarse + fine master tuning; 440 is neutral |
| `seed` | int | the only source of variation — same seed, byte-identical output |

Every option is validated: an out-of-range value or an unreadable number is refused with
a plain `ArrangeError`, never a traceback and never a silent default. Fills are emitted
only into bars marked `final` or `repeat: "end"`. An unrecognised chord token is skipped
(the bar keeps what it had) rather than failing the render.

## Determinism

Given the same grid, style, options and seed, the output is **byte-identical**. Variation
comes only from `random.Random(seed)`, seeded per chorus (`seed + chorus`).
