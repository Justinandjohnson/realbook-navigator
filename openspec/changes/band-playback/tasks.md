# Tasks — `band-playback`

Every task is done when its **evidence** line is filled in with what was actually
measured against the running system, not with what the code appears to do.

## 1. The arrangement engine — grid + style → MIDI

- [ ] 1.1 Define the engine's input as the `songbook` model, as a plain interface, and
      freeze a **tiny fixture grid** for tests in `eval/`. Read the model from
      `openspec/changes/songbook/proposal.md` and `specs/bar-grid/spec.md`, not from its
      code (which does not exist on this branch and MUST NOT be depended on): a chart is
      `{key, minor, style, tempo, time, sections[], bars[]}`, a bar is
      `{section, cells[], repeat, ending, final, rehearsal}`, a cell is `{beat, chord}`.
  - Evidence:
- [ ] 1.2 Implement `band/midi.py`: a minimal Standard MIDI File writer (format 1, 480
      ticks per quarter) with a tempo/tuning track and per-part note tracks. No third-party
      MIDI library is added.
  - Evidence:
- [ ] 1.3 Implement `band/chords.py`: parse a chord token into a root and a quality, and
      voice it to MIDI notes. An **unrecognised token MUST be skipped** (the bar is left
      as it was) rather than aborting the render or inventing a chord.
  - Evidence:
- [ ] 1.4 Implement `band/styles.py` with **exactly six styles** — `swing-medium`,
      `swing-up`, `ballad`, `bossa`, `samba`, `waltz` — each with its own tempo, time
      signature, feel and harmony/bass/drum pattern maps. Content is **our own**; no vendor
      style data.
  - Evidence:
- [ ] 1.5 Implement `band/arrange.py`: grid + style id + options → `(midi_bytes,
      bar_map)`, using a seeded RNG so the result is **deterministic for a fixed seed**.
      Fills SHALL be emitted only into repeat-end and final barlines.
  - Evidence:
- [ ] 1.6 Measure a real render: arrange the fixture grid end to end and report the bytes,
      the track count, the tempo and the tick division; assert byte-identity across two
      runs with the same seed and a difference with a different seed.
  - Evidence:
- [ ] 1.7 The **bar map is computed, not tapped**: one entry per rendered bar with the bar's
      start time in seconds, derived from the tempo map, so a loop can name bars.
  - Evidence:

## 2. The synth — offline render to a WAV

- [ ] 2.1 Pin the tools from primary sources, not memory. Vendor `spessasynth_core` at an
      exact version and record its licence, and vendor a permissively licensed SoundFont
      bank with its exact version and a checksum. Write both, with provenance, into
      `static/vendor/README.md`.
  - Evidence:
- [ ] 2.2 Vendor the browser build of the synth (a single bundled ES module built with a
      pinned bundler) into `static/vendor/`, and load it from `static/index.html` with a
      module script — the app stays a no-build vanilla SPA.
  - Evidence:
- [ ] 2.3 `window.Band.render(midiBytes)`: render the arranged MIDI **offline** to a WAV
      (no second transport, no `OfflineAudioContext` playback), following the library's own
      documented offline example. Report the sample rate and that the buffer is not silent.
  - Evidence:
- [ ] 2.4 Measure a real render: the wall-clock time to render the fixture tune, and the
      size and format of the produced WAV.
  - Evidence:
- [ ] 2.5 Confirm the release ships only permissively licensed pieces: the synth's
      licence, the bank's licence, and the bundler — no iReal SoundFont, style data, Real
      Drums audio or branding present in `static/vendor/`.
  - Evidence:

## 3. The band slot — a separate namespace

- [ ] 3.1 `POST /api/band/arrange`: body `{grid, options}` → the MIDI bytes
      (`audio/midi`) with the computed bar map in an `X-Band-Map` header. Invalid grid,
      unknown style or absurd options MUST be refused with a plain 4xx, never a traceback.
  - Evidence:
- [ ] 3.2 `POST /api/band/{tune}` stores the rendered WAV (with the bar map in
      `X-Band-Meta`) in its own directory; `GET /api/band/{tune}`, `GET
      /api/band/{tune}/file` (with Range) and `DELETE /api/band/{tune}`.
  - Evidence:
- [ ] 3.3 The player's own recording is NEVER touched: write a user recording for a tune,
      write a band track for the same tune, and show the recording file is byte-identical
      and `/api/audio/{tune}` still reports it present. The band store MUST NOT live where
      `/api/audio/{tune}` looks.
  - Evidence:
- [ ] 3.4 `GET /api/band/styles` lists the six styles with their tempo, time signature and
      feel, so the panel and the coach can offer them.
  - Evidence:

## 4. "Play with the band" — the existing Player takes over

- [ ] 4.1 A band panel in the chart sheet (open/close, style, tempo, count-in, mix,
      transpose-per-chorus, tempo-increase, A4), and one "Play with the band" button:
      get the grid, arrange, render, upload, play.
  - Evidence:
- [ ] 4.2 One minimal seam beside the solo feature's `Player.playUrl`: the band hands the
      `Player` its URL and its **computed** bar map, and writes the map into the existing
      bar-map store keyed by tune. The loop, speed and highlight maths are unchanged.
  - Evidence:
- [ ] 4.3 The grid source is `GET /api/grid/{book}/{page}` (the `songbook` interface). A
      page with no grid MUST say so plainly, not render a band from an invented grid.
  - Evidence:
- [ ] 4.4 Phone (402×874) and desktop (1280×800) browser runs: the panel opens, a band
      track renders and **plays**, the A→B loop and the pitch-preserving slow-down work on
      the generated track (not on a hand-made recording), the chart-follow highlight lands
      on a bar, and `errs: []` at both sizes. The bar map MUST match the engine's computed
      times.
  - Evidence:

## 5. Practice baked into the track (P5)

- [ ] 5.1 Per-chorus auto-transpose: a semitone-per-chorus option (cycling the twelve
      keys) that transposes each chorus in the produced MIDI and map.
  - Evidence:
- [ ] 5.2 Auto tempo-increase: a BPM-per-chorus option (1–20) reflected in the tempo map
      and the computed bar times.
  - Evidence:
- [ ] 5.3 Mix panel: mute bass and/or drums as engine options that drop those parts; the
      remainder is still a valid band track.
  - Evidence:
- [ ] 5.4 Count-in: 0, 1 or 2 bars of click before bar 1; the count-in MUST NOT be counted
      as a tune bar in the bar map (bar 1 is the first tune bar).
  - Evidence:
- [ ] 5.5 A4 tuning: an A4 value in 415–466 Hz SHALL be written as a master-tuning event
      in the MIDI; the default 440 Hz SHALL be the neutral value.
  - Evidence:

## 6. Coach tools

- [ ] 6.1 Add `play_band`, `set_style`, `set_tempo` and `count_in` to `COACH_TOOLS` in
      `server.py` and to the `case '…':` labels in `window.Coach.act` in
      `static/index.html`; add the band state to `read_screen`.
  - Evidence:
- [ ] 6.2 Raise the tool-count assertion in `test_app.py` from 42 to 46 and assert the
      four names are present.
  - Evidence:

## 7. Adversarial and verification

- [ ] 7.1 Adversarial pass over the engine and the slot: an **empty grid**, an **absurd
      tempo** (0 and 9999), an **unknown style**, a **malformed grid**, **concurrent
      renders**, **hostile job ids / tune keys** and an **oversize upload**. Each MUST fail
      cleanly with a plain message, never a traceback, never silent invention. Keep the
      script as a deliverable.
  - Evidence:
- [ ] 7.2 `test_app.py` extended and printing `ALL PASS` with the launchd keys exported.
  - Evidence:
- [ ] 7.3 `openspec validate band-playback --strict` → valid, **before** any implementation
      code (the change is committed first).
  - Evidence:
- [ ] 7.4 A written `VERIFICATION.md`: the platform, what was PROVED with exact numbers
      (real render timings, the served WAV's bytes and format, the loop and speed working
      on the generated track), the synth and bank chosen with their licences and pinned
      versions, and an explicit list of what was **NOT** verified.
  - Evidence:
