# Verification report — change `part-midi`

## 1. Platform

macOS on Apple silicon (`aarch64-apple-darwin`), Python `/opt/homebrew/bin/python3`,
the live launch agent `com.jjohnson.realbook` on port 8900 with
`REALBOOK_HOME=/Users/jjohnson/Jazz`. Nothing was run on Windows, Linux, or through
a packaged installer.

## 2. What this change is

The MIDI export could only write the whole chart: a conductor track, a count-in
click, a pianistic harmony track and a bass track, all in concert pitch. This
change adds a **per-part export**. Naming a part writes that one player's part —
the tune's changes in that instrument's own written key, on a single track, with
no count-in and no other instrument — so a horn player can load their changes into
Logic or another DAW with nothing to mute. `POST /api/chart/export/midi` accepts
`part` and, for a caller whose chart is in concert pitch, `instrument`; the editor
gained a part control beside its export buttons.

## 3. What was proved

### The scripted probes (all against the running system)

| Proof | Result |
|---|---|
| `eval/part_midi_probe.py 8900` | **`PART MIDI PROBE: ALL PASS`** — 16 checks |
| `test_app.py` (with the launch-agent keys exported) | **`ALL PASS`**, `grep -c '^  FAIL'` → **0**, **57** coach tools |
| `openspec validate part-midi --strict` (+ the other fifteen) | valid |
| Browser, desktop 1280×800 and phone 402×874 | the editor control writes the chosen part, `errs: []` at both |

### The whole-chart export (task 5.2, amended)

The no-part export is **not** byte-identical to the file HEAD wrote, and that is
deliberate: **every track of the old file began with `0xff` where a delta-time
byte belongs** (`ff 03 05 43 6c 69 63 6b …`), which is not a legal Standard MIDI
File track and is exactly what a strict importer can refuse. The delta-time byte
added to the track-name meta is the ONLY difference, proved by loading the
committed exporter (`git show HEAD:RealBook-App/chartexport/{model,theory,midi}.py`)
into a temp package, prefixing the missing byte to each of its track bodies, and
comparing — **sha `20b63e305ff90053` == `20b63e305ff90053`**. The current whole
chart is `HTTP 200, 509 bytes`, `format 1, 4 tracks, division 480`, and every
track now begins `00`.

### The sax part (tasks 5.3, 5.4)

- `HTTP 200, 403 bytes`, `attachment; filename="Part Probe.mid"`.
- **Format 1 with exactly two tracks** — a conductor and one musical track.
- Only the musical track carries notes (**32**); it is on program **65** (the
  horn), not the click channel.
- No count-in bar (the first marker is the tune's first chord).
- **8 markers**, one per chord group, each the bar's **written** chord symbol.
- The conductor carries the part's own key signature.

### The written key (tasks 2.2, 5.3)

Running the same chart with `instrument: "Eb"`: the conductor's key signature is
`fifths 3` (A major, not concert C), the markers are the written symbols
(`A^7, F#-7, B-7`), and all **32 notes moved up by exactly +9 semitones** — the
E-flat horn's own interval, so the part reads a major sixth above the piano rather
than the same pitch class an octave down. An early version of `_part_midi` shifted
the symbol and re-voiced it in the same octave, which put the E-flat part a minor
third *below* concert; that was a real defect in this change's own new code, found
by measuring, and fixed.

### Refusals (task 2.4)

- `part: "flute"` → **HTTP 400** `"'flute' is not a part this app writes (it writes sax (or horn), piano and bass)"`.
- `instrument: "Zz"` → **HTTP 400** `"'Zz' is not an instrument this app writes for (it knows BassClef, Bb, C, Eb, F)"`.

### The drift guard (task 2.5)

`chartexport.theory.INSTRUMENT_INTERVAL` is asserted equal to
`server._INSTRUMENT_INTERVAL` by `test_app.py`, so the exporter's written-key table
and the server's audio-route table can never drift apart. `theory.py` also gained
`shift_symbol` (the single symbol mover the markers use, so there is not a second
copy of `server.py`'s `_shift_symbol`).

### The editor control (tasks 4.1, 4.2)

Browser run at **1280×800** (`?v=part1`) and **402×874** (`?v=part2`): the export
section carries a `Your part` select with exactly `the whole chart`, `my part
(sax)`, `the bass`, `the piano`, an `Export my part (MIDI)` button, and the
caption *"A chart carries changes, not a melody, so this is the tune's changes as
one track in your own key — ready to load and play over."* Choosing a part and
clicking the button POSTs `{"chart": …, "part": "sax", "instrument": "C"}` and the
browser downloads `<title>.mid`. `errs: []` at both sizes. (The UI sends
`instrument: 'C'` deliberately: the editor's chart is already in the app's current
instrument's written key, so a move would transpose it twice.) — Honest note: the
editor's chart is its own blank/new grid, so its bars carried no chord cells; the
export still succeeded and was named from the chart title.

## 4. What was NOT verified

- **No real DAW import was driven.** Logic (or any DAW) was not used; the file was
  checked byte-level (a header/track/meta walker) and by a real browser download,
  not by opening it in an external program.
- **The part is the tune's CHANGES**, voiced as sustained guide tones — it is not a
  transcribed melody and does not claim to be. A Real Book chart carries changes,
  not a horn line.
- **One chart and one probe fixture** were exercised (plus the editor's own blank
  chart); other keys, times and styles were not individually measured.
- **Nothing was run on Windows or Linux**, and the change was not exercised through
  a packaged installer (the packaged sidecar embeds `static/`, so an installer
  would need `RealBook-App/src-tauri/scripts/release.sh`; the live browser app
  serves `static/` from disk and picked the UI up on reload).
- The `bass` and `piano` parts were only smoke-checked through the editor control;
  their key/marker behaviour was proved for `sax` and `Eb`.

## 5. How to run the checks yourself

```sh
cd /Users/jjohnson/Jazz/RealBook-App
/opt/homebrew/bin/python3 eval/part_midi_probe.py 8900        # PART MIDI PROBE: ALL PASS

export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:REALBOOK_HOME" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
/opt/homebrew/bin/python3 test_app.py                        # ALL PASS, 57 coach tools

cd /Users/jjohnson/Jazz && openspec validate part-midi --strict
```

The three values are live secrets: export them into the process, never print them,
and never copy one into a file, a commit or a message.
