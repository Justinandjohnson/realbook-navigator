# Tasks — `band-playback`

Every task is done when its **evidence** line is filled in with what was actually
measured against the running system, not with what the code appears to do.

## 1. The arrangement engine — grid + style → MIDI

- [x] 1.1 Define the engine's input as the `songbook` model, as a plain interface, and
      freeze a **tiny fixture grid** for tests in `eval/`. Read the model from
      `openspec/changes/songbook/proposal.md` and `specs/bar-grid/spec.md`, not from its
      code (which does not exist on this branch and MUST NOT be depended on): a chart is
      `{key, minor, style, tempo, time, sections[], bars[]}`, a bar is
      `{section, cells[], repeat, ending, final, rehearsal}`, a cell is `{beat, chord}`.
  - Evidence: `RealBook-App/eval/band_fixtures.py` — `BLUES_F` (12-bar blues in F, one bar
    with two chords, final bar flagged) and `WITH_UNKNOWN` (an unreadable token); the same
    fixture written to `eval/fixtures/blues_f.json` for the browser test. The engine's
    `validate_grid` reads only these keys; `band/` imports nothing from `songbook`
    (proved by `test_app.py`: "the engine imports and runs with no songbook code").
- [x] 1.2 Implement `band/midi.py`: a minimal Standard MIDI File writer (format 1, 480
      ticks per quarter) with a tempo/tuning track and per-part note tracks. No third-party
      MIDI library is added.
  - Evidence: `band/midi.py` (no MIDI dependency added; `requirements.txt` unchanged).
    A real render of the fixture is `MThd`, format **1**, **5** tracks, division **480**,
    2553 bytes (measured in `test_app.py` and the 8916 browser run: 2478 bytes for the
    panel's default options).
- [x] 1.3 Implement `band/chords.py`: parse a chord token into a root and a quality, and
      voice it to MIDI notes. An **unrecognised token MUST be skipped** (the bar is left
      as it was) rather than aborting the render or inventing a chord.
  - Evidence: the fixture `WITH_UNKNOWN` (containing `%%not-a-chord%%`) renders to a valid
    MIDI file (`test_app.py`: "an unknown chord token is skipped rather than failing the
    render", HTTP 200). `F7`, `Bb7`, `Gm7`, `D7`, `A7alt`, `Cmaj7` all
    parse; `chords.parse` returns `None` for garbage, which `arrange` skips.
- [x] 1.4 Implement `band/styles.py` with **exactly six styles** — `swing-medium`,
      `swing-up`, `ballad`, `bossa`, `samba`, `waltz` — each with its own tempo, time
      signature, feel and harmony/bass/drum pattern maps. Content is **our own**; no vendor
      style data.
  - Evidence: `GET /api/band/styles` returns exactly six, each with tempo and feel:
    `swing-medium, swing-up, ballad, bossa, samba, waltz` (asserted in `test_app.py`).
    Content is hand-written in `band/styles.py`; no vendor chart, MIDI pack or style data
    is present.
- [x] 1.5 Implement `band/arrange.py`: grid + style id + options → `(midi_bytes,
      bar_map)`, using a seeded RNG so the result is **deterministic for a fixed seed**.
      Fills SHALL be emitted only into repeat-end and final barlines.
  - Evidence: `band/arrange.py`. `test_app.py`: "the same seed reproduces the arrangement
    byte for byte" (PASS) and "a different seed varies the arrangement" (PASS), and "a drum
    fill lands in the final bar and not in a plain one — bar1=7 bar12=10".
- [x] 1.6 Measure a real render: arrange the fixture grid end to end and report the bytes,
      the track count, the tempo and the tick division; assert byte-identity across two
      runs with the same seed and a difference with a different seed.
  - Evidence: fixture (12 bars, 160 BPM) → **2553 bytes**, format 1, **5 tracks**,
    480 PPQ, tempo meta **160.0 BPM**; engine call **1.39 ms** (Python,
    `/opt/homebrew/bin/python3`). Same seed → identical bytes; seed 2 → different bytes.
- [x] 1.7 The **bar map is computed, not tapped**: one entry per rendered bar with the bar's
      start time in seconds, derived from the tempo map, so a loop can name bars.
  - Evidence: bar map `[0.0, 1.5, 3.0, 4.5, 6.0, …]` for 12 bars at 160 BPM 4/4 (bar =
    1.5 s), asserted in `test_app.py` ("the bar map is computed for every bar", "the bar
    times are the tempo's bar length apart"). In the browser, `window.Player.map` read back
    as `[0, 1.5, 3, 4.5, 6]` — the engine's own times.

## 2. The synth — offline render to a WAV

- [x] 2.1 Pin the tools from primary sources, not memory. Vendor `spessasynth_core` at an
      exact version and record its licence, and vendor a permissively licensed SoundFont
      bank with its exact version and a checksum. Write both, with provenance, into
      `static/vendor/README.md`.
  - Evidence: **`spessasynth_core` 4.4.12, Apache-2.0 (© 2026 Spessasus)** — read from the
    upstream repo and the npm registry, not memory (note: the change brief said "MIT"; the
    current upstream README and `package.json` say **Apache-2.0**, which is recorded
    honestly). **GeneralUser GS** bank (`GeneralUserGS.sf3`), GeneralUser GS License v2.0
    (permissive; ScanCode key `generaluser-gs-2.0`). Provenance, versions, sizes and
    sha256 pins in `static/vendor/README.md`; licences in
    `spessasynth_core.LICENSE.txt`, `fflate.LICENSE.txt`, `stb-vorbis.LICENSE.txt`,
    `GeneralUserGS.LICENSE.txt`.
- [x] 2.2 Vendor the browser build of the synth (a single bundled ES module built with a
      pinned bundler) into `static/vendor/`, and load it from `static/index.html` with a
      module script — the app stays a no-build vanilla SPA.
  - Evidence: `static/vendor/spessasynth_core.min.js`, **833,189 bytes**, one self-contained
    ESM produced by `build_spessasynth.sh` with **esbuild 0.28.1** (fflate 0.8.3 and
    stb-vorbis 0.0.8, WASM inlined, folded in). Loaded with a lazy dynamic `import()` in
    `static/index.html` — no build step at runtime, no CDN.
- [x] 2.3 `window.Band.render(midiBytes)`: render the arranged MIDI **offline** to a WAV
      (no second transport, no `OfflineAudioContext` playback), following the library's own
      documented offline example. Report the sample rate and that the buffer is not silent.
  - Evidence: `window.BandSynth.render` follows `spessasynth_core`'s documented offline
    example (`SpessaSynthProcessor.process` into two `Float32Array`s + `audioToWav`), no
    AudioWorklet and no `OfflineAudioContext`. Browser run: the served WAV is
    **44100 Hz, stereo, 16-bit**, data length 3,572,100 bytes, **peak 32766 / RMS −16.1 dB**
    (definitely not silent).
- [x] 2.4 Measure a real render: the wall-clock time to render the fixture tune, and the
      size and format of the produced WAV.
  - Evidence: an 18-second tune (12 bars, 160 BPM) rendered in **757 ms** and **1013 ms**
    wall on two runs (incl. arrange + synth + upload) in the browser on this machine; the
    WAV is **3,572,144 bytes** (20.25 s @ 44.1 kHz stereo 16-bit), served at
    `/api/band/{tune}/file`.
- [x] 2.5 Confirm the release ships only permissively licensed pieces: the synth's
      licence, the bank's licence, and the bundler — no iReal SoundFont, style data, Real
      Drums audio or branding present in `static/vendor/`.
  - Evidence: `test_app.py` — "SpessaSynth is vendored with its Apache-2.0 licence",
    "the GeneralUser GS bank is vendored, pinned by checksum and freely licensed", and
    "no vendor SoundFont, style pack or branding is vendored" (asserts no `irealsound*`,
    `.mid` or `.m4a` file in `static/vendor/`). All PASS.

## 3. The band slot — a separate namespace

- [x] 3.1 `POST /api/band/arrange`: body `{grid, options}` → the MIDI bytes
      (`audio/midi`) with the computed bar map in an `X-Band-Map` header. Invalid grid,
      unknown style or absurd options MUST be refused with a plain 4xx, never a traceback.
  - Evidence: route returns 200 `audio/midi` with the `X-Band-Map` header (12 bars,
    tempo 160). Refusals: empty grid 400, malformed grid 400, grid-not-a-chart 400,
    unknown style 400, tempo 0 / 9999 400, count-in 9 400, A4 300 400, unreadable body 400.
    All in `test_app.py` and `eval/band_adversarial.py` (both ALL PASS).
- [x] 3.2 `POST /api/band/{tune}` stores the rendered WAV (with the bar map in
      `X-Band-Meta`) in its own directory; `GET /api/band/{tune}`, `GET
      /api/band/{tune}/file` (with Range) and `DELETE /api/band/{tune}`.
  - Evidence: stored → `GET` reports present with the computed 12-bar map; `GET …/file`
    with `Range: bytes=0-9` returns **206** and 10 bytes; `DELETE` removes 2 files
    (`.wav` + `.json`); posting twice leaves exactly 2 files (replace, not duplicate).
- [x] 3.3 The player's own recording is NEVER touched: write a user recording for a tune,
      write a band track for the same tune, and show the recording file is byte-identical
      and `/api/audio/{tune}` still reports it present. The band store MUST NOT live where
      `/api/audio/{tune}` looks.
  - Evidence: `test_app.py` — the recording's sha256 is equal before and after a band
    upload, `/api/audio/{tune}` still reports it present, and the band route, the band file
    and the audio file are all different (`/api/band/{tune}/file` == the WAV,
    `/api/audio/{tune}/file` == the recording). Defect found & fixed: the store default was
    `…/band`, which collided with the `band/` Python package; renamed to `band_tracks/`
    (and gitignored).
- [x] 3.4 `GET /api/band/styles` lists the six styles with their tempo, time signature and
      feel, so the panel and the coach can offer them.
  - Evidence: returns six rows with `id, name, time, tempo, feel, description`
    (asserted in `test_app.py`; the browser panel renders all six style options).

## 4. "Play with the band" — the existing Player takes over

- [x] 4.1 A band panel in the chart sheet (open/close, style, tempo, count-in, mix,
      transpose-per-chorus, tempo-increase, A4), and one "Play with the band" button:
      get the grid, arrange, render, upload, play.
  - Evidence: `#sh-band-btn` opens `#sh-band`; the panel renders the six styles and the
    options. Browser run: `panel_open: true`, six style options, and a click on
    `#band-go` produced a real track ("Playing the band — 12 bars in Medium Swing at
    160 BPM.").
- [x] 4.2 One minimal seam beside the solo feature's `Player.playUrl`: the band hands the
      `Player` its URL and its **computed** bar map, and writes the map into the existing
      bar-map store keyed by tune. The loop, speed and highlight maths are unchanged.
  - Evidence: `Player.playBand(url, bars, page)` installs the map and reuses `render()`,
    `drawSync()`, `paint()`; the A→B loop and slow-down are the existing transport.
    Browser: `recording: true`, `bars_mapped: 12`, `sync: true`, `preservesPitch: true`;
    the map was written to the `maps` IndexedDB store.
- [x] 4.3 The grid source is `GET /api/grid/{book}/{page}` (the `songbook` interface). A
      page with no grid MUST say so plainly, not render a band from an invented grid.
  - Evidence: the panel fetches `/api/grid/{book}/{page}`; with that route answering 404
    the panel says "This tune has no chart grid yet, and the band plays from a grid…" and
    renders nothing (browser run, `refusal.ok: false`).
- [x] 4.4 Phone (402×874) and desktop (1280×800) browser runs: the panel opens, a band
      track renders and **plays**, the A→B loop and the pitch-preserving slow-down work on
      the generated track (not on a hand-made recording), the chart-follow highlight lands
      on a bar, and `errs: []` at both sizes. The bar map MUST match the engine's computed
      times.
  - Evidence: desktop — `errs: []`; playing with the clock advancing **1.51 s → 2.92 s**;
    `set_loop {from:3,to:5}` → `a=3.0, b=7.5`, jumping to 8.0 **wrapped to 3.63**;
    `setSpeed(0.6)` → rate 0.6, pitch preserved; the sync highlight drew (`display:block`,
    `width:25%` = one bar of four). Phone — `errs: []`, pane slid up as a sheet
    (`position:absolute`), playing 1.39 s → 2.59 s, 12 bars. The bar map read back as
    `[0, 1.5, 3, 4.5, 6]` — the engine's computed times.

## 5. Practice baked into the track (P5)

- [x] 5.1 Per-chorus auto-transpose: a semitone-per-chorus option (cycling the twelve
      keys) that transposes each chorus in the produced MIDI and map.
  - Evidence: `test_app.py` runs 3 choruses and asserts 36 map bars; the engine applies
    `semis = chorus * transpose_per_chorus` to the harmony and bass notes. Browser run:
    `choruses: 2, transpose_per_chorus: 2` → 24 bars, chorus-2 bar 1 at 16.8 s.
- [x] 5.2 Auto tempo-increase: a BPM-per-chorus option (1–20) reflected in the tempo map
    and the computed bar times.
  - Evidence: `test_app.py` — "the tempo increases each chorus" (chorus-3 bar 1.3636 s <
    chorus-1 bar 1.5000 s). Defect found & fixed: the first cut priced every bar with the
    current chorus's bar length, so a later faster chorus moved earlier bars backwards; the
    bar times are now computed from each chorus's own start.
- [x] 5.3 Mix panel: mute bass and/or drums as engine options that drop those parts; the
    remainder is still a valid band track.
  - Evidence: `test_app.py` — muting both leaves **3 tracks** (conductor + harmony + click),
    muting bass alone leaves **4**; both are valid format-1 files.
- [x] 5.4 Count-in: 0, 1 or 2 bars of click before bar 1; the count-in MUST NOT be counted
    as a tune bar in the bar map (bar 1 is the first tune bar).
  - Evidence: `test_app.py` — a 1-bar count-in gives **4 click notes** all before tick 1920
    (bar 1), and the map's first bar starts at `count_in_seconds` (= 1.5 s at 160 BPM).
    Browser: a 2-bar count-in at 200 BPM puts bar 1 at **2.4 s** (= 2 × 4 × 60/200).
- [x] 5.5 A4 tuning: an A4 value in 415–466 Hz SHALL be written as a master-tuning event
    in the MIDI; the default 440 Hz SHALL be the neutral value.
  - Evidence: `test_app.py` — A4 415 → **−101.271 cents**, written as GM coarse (RPN 0x0002)
    **and** fine (RPN 0x0001) tuning on the note tracks; A4 440 → **no tuning event**. The
    coarse+fine pair is why the full 415–466 Hz window is exact (fine alone covers ±100 c).

## 6. Coach tools

- [x] 6.1 Add `play_band`, `set_style`, `set_tempo` and `count_in` to `COACH_TOOLS` in
      `server.py` and to the `case '…':` labels in `window.Coach.act` in
      `static/index.html`; add the band state to `read_screen`.
  - Evidence: the four tools are in `COACH_TOOLS`; the four `case` labels are in
    `Coach.act`; `read_screen` carries `playback.band`. Browser run: `set_style bossa` →
    ok; `set_style nirvana` → refused; `set_tempo 200` → ok; `set_tempo 9999` → refused;
    `count_in 2` → ok; `count_in 5` → refused; `play_band` → `{ok:true, bars:24}`;
    `read_screen` band = `{style:"bossa", tempo:200, count_in:2, present:true, …}`.
- [x] 6.2 Raise the tool-count assertion in `test_app.py` from 42 to 46 and assert the
      four names are present.
  - Evidence: `test_app.py` asserts `len(_names) == 46` and the four names; **ALL PASS**
    (the count printed as "46 tools").

## 7. Adversarial and verification

- [x] 7.1 Adversarial pass over the engine and the slot: an **empty grid**, an **absurd
      tempo** (0 and 9999), an **unknown style**, a **malformed grid**, **concurrent
      renders**, **hostile job ids / tune keys** and an **oversize upload**. Each MUST fail
      cleanly with a plain message, never a traceback, never silent invention. Keep the
      script as a deliverable.
  - Evidence: `eval/band_adversarial.py` — **ALL PASS (adversarial)**: 40+ hostile inputs
    (None/str/list grids, 2000-bar chart, 13-beat metre, tempo 0/−5/9999/"abc", count-in
    −1/3, choruses 0/25/"abc", transpose ±12, tempo-increase 21/−1, A4 0/300/500/"x",
    unknown/empty/numeric style, non-JSON/array/string bodies, tune keys `../../etc`,
    `a..b`, `x/y`, `.`, `..`, `%00`, oversize/non-WAV/empty uploads) all refused cleanly,
    and **20/20 concurrent arrangements byte-identical**. Two defects found and fixed here:
    a non-numeric A4 silently defaulted to 440 (now refused), and `int()` coercion raised a
    bare `ValueError` instead of a plain `ArrangeError` (now a plain refusal).
- [x] 7.2 `test_app.py` extended and printing `ALL PASS` with the launchd keys exported.
  - Evidence: `ALL PASS` (73 band/solo/app checks), run with `REALBOOK_HOME`,
    `OPENAI_API_KEY`, `OPENROUTER_API_KEY` exported from the launchd plist.
- [x] 7.3 `openspec validate band-playback --strict` → valid, **before** any implementation
      code (the change is committed first).
  - Evidence: `Change 'band-playback' is valid`, run **before** any implementation code;
    the change is commit `8af7f17`, the implementation a later commit.
- [x] 7.4 A written `VERIFICATION.md`: the platform, what was PROVED with exact numbers
      (real render timings, the served WAV's bytes and format, the loop and speed working
      on the generated track), the synth and bank chosen with their licences and pinned
      versions, and an explicit list of what was **NOT** verified.
  - Evidence: `openspec/changes/band-playback/VERIFICATION.md`.

## 8. Follow-up, after the merge (the three items this change's VERIFICATION left open)

- [x] 8.1 The band pane's page numbering, resolved against the app's own rule
  - Evidence: the pane sent `cur.pdf_page` raw, and on an instrument other than the one the chord
    read covers (it reads the E flat edition) that number names a **different tune**. Measured live:
    `/api/search?q=autumn&inst=C` → `pdf_page 46` while `&inst=Eb` → `pdf_page 40`;
    `/api/grid/rb1/46` → **422** while `/api/grid/rb1/40` → **200, 32 bars, AUTUMN IN NEW YORK**; and
    `/api/changes/rb1/46` without a title is a different tune ("Beneath It All", 13 chords).
    `/api/grid` now takes the same `instrument` + `title` hand-off `/api/changes` already has —
    `def api_grid(book, page, instrument="", title="")`, resolving through `_eb_page_for`, 404 when
    the title is not in the E flat read, 400 on an unknown instrument, `page_read` in the reply — and
    the pane's `getGrid()` sends `instrument` plus the title whenever the instrument is not E flat.
    Verified live: `/api/grid/rb1/46?instrument=C&title=AUTUMN%20IN%20NEW%20YORK` → 200 with
    `page_read 40`, 32 bars, 54 cells; `/api/grid/rb1/46` → 422; a wrong title → 404;
    `instrument=Zz` → 400. In the browser, opening AUTUMN IN NEW YORK on the C instrument probes that
    exact URL and the band plays. The `normaliseGrid` seam this change flagged was checked at the
    same time: `build_grid`'s shape (`bars[].cells[]` plus a flat `cells[]`) passes through it
    unchanged.
- [x] 8.2 The chart's metre, which the engine could not read
  - Evidence: `validate_grid` did `int(grid.get("time"))` while the model and `/api/grid` serve the
    metre as a string (`songbook/model.py` `time: str = "4/4"`), so `Band.play()` refused with "the
    chart's time signature was not readable" in 38 ms and the synth never ran (which is also why no
    earlier rAF figure was ever a synth baseline). `band/arrange.py` now has `_time_signature(v)`
    returning `(beats, num, den)` — an int, a `"N/D"` string, or nothing (4/4) — refusing exactly and
    plainly when it cannot count the value; the denominator rides through `cond.time_signature` and
    the `X-Band-Map` header carries `meter`. Verified: int `4` and the string `"4/4"` arrange
    **byte-identical**; metre `[4, 4]`; `"6/8"` written as meta `0x58` payload `06 03` with 3
    quarter-note beats; `"7/8"` → 400. Three real bugs were found doing it: a two-target unpack of a
    three-value return, locals named `_num`/`_den` shadowing the module's own `_num()` helper (making
    every call raise `TypeError: 'int' object is not callable`), and `arrange()` building its own
    result dict, so the new `meter` key had to be added there too or every request 500'd.
- [x] 8.3 The render moved off the main thread
  - Evidence: the synthesis loop ran inline and blocked the page. Measured on the live app **before**:
    a single `requestAnimationFrame` gap of **961 ms** while the band rendered. The loop now lives in
    `static/band-render.js`, a module worker (`new Worker('/static/band-render.js', {type:'module'})`)
    that imports the vendored synth, fetches the bank once and posts the WAV back as a transferable
    ArrayBuffer; `window.BandSynth.render(midi, opts) → Promise<Blob>` is unchanged, so the band pane
    changed only in how the worker is started and awaited. Measured **after**: the same render gave
    **max gap 21 ms, 0 gaps over 60 ms, 0 over 100 ms**, the same 32-bar tune rendered 49.63 s of
    audio served as 8,753,896 b `RIFF/WAVE`, `errs: []`, and the worker's own script fetched with
    status 200. **No fallback**: with `band-render.js` blocked at the network layer, `Band.play()`
    returns `{ok:false, error:"render failed"}` in 61 ms and leaves the player untouched rather than
    pretending to have a track.
