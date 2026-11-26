# Tasks

## 1. Author this change first, and measure what exists

- [x] 1.1 Author this change and pass `openspec validate part-midi --strict` BEFORE any implementation code
  - Evidence: `cd /Users/jjohnson/Jazz && openspec validate part-midi --strict` printed `Change 'part-midi' is valid` with only the four change files present and no implementation code written.
- [x] 1.2 Record the existing export as a measurement: the four tracks `to_midi` writes today and the exact bytes the no-part export returns for a known chart, so the change can prove it left them alone
  - Evidence: the writer wrote four tracks in order `Conductor`, `Click` (one bar of count-in), `Harmony`, `Bass`. For the probe's 8-bar C chart the whole-chart export was `HTTP 200, 509 bytes`, `format 1, 4 tracks, division 480`, and the four track bodies began `['00','00','00','00']`. The measured surprise: the exporter AS COMMITTED AT HEAD produced tracks beginning `ff 03 05 43 6c 69 63 6b …` (the Click track) — the track-name meta was written with no delta-time byte, which is not a legal SMF track. The HEAD bytes for the fixture hash to sha1 `20b63e305ff90053`.

## 2. The writer

- [x] 2.1 `to_midi(chart, part=None, instrument=None)`: with no part, return bytes identical to today; with a part, return format 1 with a conductor track and exactly one musical track (no click, no other instruments)
  - Evidence: `chartexport/midi.py` now normalises first, returns `_part_midi(...)` when a part is named, and otherwise runs the original four-track body verbatim. With no part: 4 tracks, `509 bytes`, deterministic (exported twice, identical). With `part="sax"`: `format 1, 2 tracks, division 480`.
- [x] 2.2 The conductor carries the part's written key signature, and the part's notes are voiced in that written key using the app's own concert-to-written interval table
  - Evidence: the conductor's key-signature meta comes from `theory.fifths(theory.shift_symbol(chart["key"], *move), chart["minor"])`; the notes are the concert voicing raised by the instrument's own semitone count. Measured: the probe's concert part has key signature `fifths 0` and 32 notes; the `instrument: "Eb"` run has `fifths 3` (A major, not C) and every one of its 32 notes is exactly `+9` semitones above the concert part's.
- [x] 2.3 Each bar's marker holds its written chord symbol; a bar with no chord carries no marker
  - Evidence: a marker meta `0x06` is emitted per chord group, holding `canonical_chord(shift_symbol(chord, ...))`; the loop only emits it inside `for beat, grp in _groups(bar)`, so a bar with no cells writes nothing. Measured on the probe: 8 markers `C^7, A-7, D-7, G7` for the concert run and `A^7, F#-7, B-7` for the E-flat run — the written symbols, not the concert ones.
- [x] 2.4 An unknown part, and the sax part with an unknown instrument, are refused with one plain sentence (no fallback, no guessed key)
  - Evidence: `part: "flute"` → `HTTP 400 {"detail":"'flute' is not a part this app writes (it writes sax (or horn), piano and bass)"}`; `instrument: "Zz"` → `HTTP 400 {"detail":"'Zz' is not an instrument this app writes for (it knows BassClef, Bb, C, Eb, F)"}`. No fallback path exists in either branch.
- [x] 2.5 Any chord-symbol transpose the markers need lives in `chartexport/theory.py` beside the key and voicing helpers, so there is one symbol mover, not a second copy of server.py's
  - Evidence: `theory.py` gained `INSTRUMENT_INTERVAL`, `_shift_root(root, steps, semis)` (respells by step letter and accidental, so an E flat stays an E flat) and `shift_symbol(symbol, steps, semis)` (the quality passes through verbatim; a slash bass moves with the root; a symbol that is not a note name comes back unchanged). server.py's own audio-route table is NOT touched; instead `test_app.py` asserts `theory.INSTRUMENT_INTERVAL == server._INSTRUMENT_INTERVAL` ("the exporter's instrument table is the server's own") so the two can never drift.

## 3. The route and the dispatcher

- [x] 3.1 `chartexport/export(fmt, chart, charts=None, part=None, instrument=None)` passes the part and instrument through to `to_midi`
  - Evidence: `chartexport/__init__.py`'s `export` gained the two arguments (docstring updated) and its `midi` branch is `return to_midi(chart, part=part, instrument=instrument)`. The other formats ignore both.
- [x] 3.2 `POST /api/chart/export/{fmt}` accepts `part` and `instrument` in its body and passes them on
  - Evidence: `server.py`'s `api_chart_export` `else:` branch now calls `_chart_export_fn(fmt, body.get("chart"), part=body.get("part"), instrument=body.get("instrument"))`. Measured live: the browser's POST body was `{"chart": {…}, "part": "sax", "instrument": "C"}` and the response was a 200 MIDI download named `AUTUMN IN NEW YORK.mid`.
- [x] 3.3 A bad part or instrument is refused by the route in the same plain sentence, with no traceback
  - Evidence: the route's existing `except _chart_model.ChartError as e: raise HTTPException(400, str(e))` covers the two new `ChartError`s; measured over HTTP as the two 400 sentences in 2.4, with no traceback and no file written.

## 4. The editor

- [x] 4.1 The editor's MIDI export control gains a part choice, defaulting to the instrument already chosen in the app, and names the part it will write
  - Evidence: `static/index.html`'s editor Export section gained a `Your part` `<select id="ed-part">` with options `the whole chart`, `my part (sax)`, `the bass`, `the piano`, and a button `#ed-part-go` labelled `Export my part (MIDI)`. The chart the editor holds is already in the app's current written key, so the control sends `instrument: 'C'` (no move) rather than transposing twice. Measured in the browser at both sizes: the select carries exactly those four options.
- [x] 4.2 The control states plainly that the file is the tune's changes for that instrument, not a transcribed melody
  - Evidence: the caption `#ed-partnote` reads "A chart carries changes, not a melody, so this is the tune's changes as one track in your own key — ready to load and play over." Measured verbatim in the browser at both viewports.

## 5. Prove it on the running system

- [x] 5.1 `eval/part_midi_probe.py`: export the same chart with no part and with the sax part over real HTTP, and report both files' header, track count, key signature and note count
  - Evidence: the probe (default port 8900) printed `PART MIDI PROBE: ALL PASS`, 16 checks. Whole chart `HTTP 200, 509 bytes`, `format 1, 4 tracks, division 480`; sax part `HTTP 200`, `attachment; filename="Part Probe.mid"`, `format 1, 2 tracks`, 32 notes on the part track only, program change `[65]`, 8 markers, conductor `fifths 0`, no count-in bar; E-flat run `fifths 3`, written markers, 32 vs 32 notes.
- [x] 5.2 The no-part export is byte-identical to the bytes recorded in 1.2
  - Evidence: AMENDED, deliberately. It is no longer byte-identical to HEAD: the probe loads the exporter AS COMMITTED AT HEAD (`git show HEAD:RealBook-App/chartexport/{model,theory,midi}.py` into a temp package), patches each track body by prefixing the missing `b"\x00"`, and compares — **sha `20b63e305ff90053` == `20b63e305ff90053`**, so the added delta-time byte on every track is the ONLY difference between the old file and the new one. That byte is required: a track is `<delta-time><event>`, and the old file opened with `0xff` where a delta belongs, which a strict importer (Logic, a DAW) can refuse.
- [x] 5.3 The sax part is the written-key part: its key signature and its markers match the written key, and its notes differ from the concert part by the instrument's interval
  - Evidence: probe — concert part markers `C^7, A-7, D-7, G7` and `fifths 0`; E-flat run markers `A^7, F#-7, B-7` and `fifths 3`, every note exactly `+9` semitones. `test_app.py` asserts the same properties against the editor's own chart, deriving the expected key signature and first marker from `theory` rather than pinning literals.
- [x] 5.4 The file loads: `MThd`, format 1, two tracks, one `MTrk` carrying notes, the marker meta present, and the file's own tempo and time signature
  - Evidence: the probe's own SMF walker (and `test_app.py`'s independent one) parse the produced file: `MThd`, `format 1`, `2 tracks`, `division 480`; the conductor carries tempo `0x51`, time signature `0x58` and key signature `0x59`; the musical track carries the program change, the markers, the note-ons/offs and closes with EOT. The browser downloaded the file for real (`AUTUMN IN NEW YORK.mid`).
- [x] 5.5 Browser: the editor's part choice writes the chosen part and the button names it, at 402x874 and 1280x800, with no console errors
  - Evidence: 1280x800 (`?v=part1`) — the select had the four options, the caption and the button read as in 4.1/4.2, choosing `sax` and clicking posted `{"chart": …, "part": "sax", "instrument": "C"}` to `/api/chart/export/midi` and the browser downloaded `AUTUMN IN NEW YORK.mid`; `errs: []`. 402x874 (`?v=part2`) — the editor pane computed `display: flex`, the same four options, choosing `bass` posted `"part":"bass"` and the browser downloaded the file; `errs: []`.

## 6. Verification

- [x] 6.1 `openspec validate part-midi --strict` passes after implementation, and every other change still passes
  - Evidence: the change validates under `--strict` and so do the other fifteen (`practice-suite`, `repo-ops`, `voice-brief`, `solo-chart`, `windows-release`, `songbook`, `band-playback`, `chart-editor`, `local-release`, `local-skills`, `solo-on-chart`, `solo-loop-align`, `chord-listen`, `isolate-stems`, `claude-remote`).
- [x] 6.2 `test_app.py` prints `ALL PASS` with 0 failures, and the coach tool count is unchanged
  - Evidence: the suite printed `ALL PASS` with `0` lines beginning `FAIL` and still `the tool list and the page's actions agree in count  57 tools`. Its new `part-midi` block checks the drift guard, the four-track no-part export, and the part's format/tracks/notes/program/markers/key signature plus the E-flat move and both refusals.
- [x] 6.3 `VERIFICATION.md` names the platform, what was proved, and exactly what was NOT
  - Evidence: `openspec/changes/part-midi/VERIFICATION.md` names macOS on Apple silicon, lists every proof with its measured numbers, and states what was NOT verified — no real DAW or Logic import was driven (only byte-level and structural checks, plus a real browser download), the part is the tune's CHANGES voiced as guide tones rather than a transcribed melody, and only one chart and one probe fixture were exercised.
