# Proposal

## Why

Today the only MIDI the app makes is the whole chart, and it is written for a
piano trio: a conductor track, a count-in click, a pianistic harmony track and a
bass track, all in concert pitch. A horn player who wants to work on a tune in
another program gets the whole arrangement, has to mute the tracks they do not
want, and reads everything a written key away from the page they practise from.
The player asked for their own part: the tune's changes, in their own key, on one
track, ready to drop into Logic and solo over.

A Real Book chart carries CHANGES, not a horn line, so the part a player loads is
the tune's changes voiced for their instrument. That is exactly what belongs in a
DAW, and saying it plainly is better than implying the app transcribes a solo
that does not exist.

## What Changes

- `chartexport/midi.py`'s `to_midi(chart)` becomes
  `to_midi(chart, part=None, instrument=None)`. **With no `part` it returns bytes
  identical to today** (conductor, click, harmony, bass), so the existing tests
  and the existing export are untouched.
- Naming a part returns a **format-1 file with two tracks**: a conductor (tempo,
  time signature, and the key signature of that part's own written key) and
  exactly one musical track for the part - no count-in click and no other
  instruments.
- `part="sax"` is the horn's part: the tune's changes voiced in the player's
  **written** key, using the app's own concert -> written interval table (the one
  the changes view and the chord recogniser already use), with each bar carrying
  a marker holding that bar's written chord symbol so the imported file reads
  correctly in a DAW.
- `part="piano"` and `part="bass"` are the concert-pitch parts the writer already
  knows, each on its own single track.
- An unknown part, or an unknown instrument for the sax part, is refused in one
  plain sentence - never a traceback and never a silent guess at a key.
- `chartexport.export(...)` and `POST /api/chart/export/{fmt}` carry the two new
  arguments; the editor's MIDI export gains a part choice that defaults to the
  instrument already chosen in the app, and the file name says which part it is.

## Capabilities

### New Capabilities

- `part-midi`: one instrument's part exported from a chart as a Standard MIDI
  File, in that instrument's own written key, ready to load into another program.

### Modified Capabilities

None. `openspec/specs/` holds no archived capability yet, so this delta adds a
new capability rather than modifying one.

## Impact

- Modified: `RealBook-App/chartexport/midi.py`, `RealBook-App/chartexport/__init__.py`,
  `RealBook-App/server.py` (the export route), `RealBook-App/static/index.html`
  (the editor's export button), `RealBook-App/test_app.py`.
- Added: `openspec/changes/part-midi/**`, `RealBook-App/eval/part_midi_probe.py`.
- Dependencies: none added. The writer stays pure standard library.
- Unchanged: the no-part export bytes, every other export format, the band
  engine's own arrangement, and the chart store.
