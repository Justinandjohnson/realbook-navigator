# Design

## Context

The app is a local web application: a single-file FastAPI service (`RealBook-App/server.py`, 31
routes, PyMuPDF for page rendering) serving a no-build vanilla-JS SPA
(`RealBook-App/static/index.html`). It runs under a macOS LaunchAgent on port 8900 and reads its
content from sibling folders (`RealBook-All`, `RealBook-Eb`, `Library`, `Exercises`) whose paths are
hard-coded as module constants. The voice coach is a fixed tool surface: `COACH_TOOLS` on the server
and a matching `case '<name>':` in `window.Coach.act` in the SPA.

Constraints that shape this design:

- **No build step.** The SPA is one inline `<style>` and one `<script>`; anything added must load as
  a plain `<script>`/`<script type="module">` or be vendored inline. No bundler, no npm runtime.
- **No audio exists in the project.** A search across `~/Jazz` found zero audio files, and
  `/api/tracks` returns only external search links. So playback must play a file the player supplies.
- **Tune changes are machine-read chords only.** `/api/harmony/{book}/{page}` returns
  `{key, chords[], chord_line, ...}` read by a vision model. `Library/musicxml/` contains 36 files,
  all exercise pages — there is no MusicXML for any tune.
- **Scanned charts have no per-bar geometry.** Page images are raster; bar rectangles are not known
  to the server.
- **Disk is tight** (19 GiB free of 926 GiB) and the library is ~3 GB.

See `proposal.md` for motivation and `specs/` for the requirements this design satisfies.

## Goals / Non-Goals

**Goals**

- Add playback, looping, tempo, chart sync, transpose, metronome, tuner, tracker and annotations to
  the existing SPA without introducing a build step.
- Add them to the coach's tool surface in the same shape as the existing 25 tools.
- Package the app as a real macOS and Windows application that brings its books with it.

**Non-Goals**

- iOS. Deferred by the owner's instruction; the design keeps the door open by confining platform
  assumptions to the packaging layer, but nothing here builds a mobile target.
- Streaming backing tracks. There is no licensed audio to stream; the player's own file is the source.
- Auto-detecting bar times from audio. Bar maps are authored by the player (see Decisions).
- Melody recognition or transcription.

## Decisions

### D1 — Playback is the browser's own `<audio>` element

One `<audio>` element with `preservesPitch = true` (also set `webkitPreservesPitch` and
`mozPreservesPitch`) and `playbackRate` for speed. `preservesPitch` performs WSOLA time-stretching in
the engine, which is clean from 0.5× to 1.5× and needs no dependency. The A→B loop is a
`requestAnimationFrame` watcher that resets `currentTime` to the loop start once it passes the loop
end (~16 ms granularity, inaudible for practice).

- *Alternatives considered:* Web Audio `AudioBufferSourceNode` has sample-accurate `loopStart`/
  `loopEnd`, but its `playbackRate` **resamples**, so slowing down moves the pitch — fatal for the
  core requirement. Howler.js adds no stretch engine. Tone.js and GrainPlayer are heavy and sound
  worse than WSOLA for critical listening. Rubber Band WASM is the best-quality engine but is
  GPL-2.0, which cannot ship on the Apple App Stores.
- *Escape hatch if extreme slow-down ever sounds smeared:* vendor `@soundtouchjs/audio-worklet`
  (MPL-2.0, ~23 kB, loads via `audioWorklet.addModule()`). Not adopted now; noted only because it is
  the one compatible option.

### D2 — The bar→time map is authored, in media time

Because `currentTime` is **media** time and is unaffected by `playbackRate`, a bar→time map in
seconds stays valid at every tempo. The player authors it once per recording: mark the start of each
bar while listening. This mirrors how Soundslice's syncpoints and Transcribe!'s markers work.

- *Alternatives considered:* deriving bar times from tempo + time signature assumes a metronomic
  performance and is wrong on any real recording. Waveform beat detection is unreliable on jazz.

### D3 — The highlight works where geometry is known

On the **rendered chord sheet** the renderer exposes exact measure boxes, so the current bar
highlights precisely. On the **scanned page** bar geometry is unknown, so the highlight draws over
the bar rectangles the player has marked with the annotation tool; if the played bars have not been
marked, the app shows the current bar in the transport and says the page is not marked yet. It never
guesses a position.

### D4 — Transpose the changes on the server as chord symbols; keep OSMD for real notation

**This reverses an earlier decision in this document, on measured evidence.** The first plan was to
emit chord-only MusicXML from the machine-read changes and let OpenSheetMusicDisplay transpose and
render it. A probe against the vendored bundle killed that plan on two counts:

1. **OSMD discards the book's chord quality.** It ignores the `<kind text="…">` override and
   re-synthesises its own label from root + kind. Measured on Autumn in New York
   (`rb1` p40): `E-7` rendered as `Em7`, `G6` as `Gmaj6`, and `B7b9` rendered as bare **`B`** —
   the alteration dropped entirely, because `7b9` falls outside MusicXML's `<kind>` vocabulary.
   Jazz changes are mostly outside that vocabulary (altered, sus, add, slash, 13(#11)…), so the
   chord sheet would be visibly wrong for exactly the chords players care about.
2. **Integer transposition mis-spells enharmonics.** `osmd.Sheet.Transpose = 3` from E♭ produced
   `A#maj6` and `E#maj7` — sharp-biased spellings, not the B♭ and F a player expects.

So the transpose is done where the data actually lives: **the server re-spells the chord symbols
and the app renders them in its own typography.** The algorithm is interval-based — the new root's
letter advances by the interval's diatonic steps and the accidental is then adjusted so the pitch
class is right — which is what makes the accidental correct for the destination key rather than
chosen mod 12. The chord's suffix is carried through **verbatim** (`-7`, `MA7`, `7b9`, `13(#11)`,
`/E`), so the book's symbol survives intact and only the root moves.

Only the root is parsed, and deliberately so: across all 1,900 harmony pages there are 62,324 chord
tokens in 4,213 distinct spellings, of which **97.33 % parse to a root**; the remainder are `NC` /
`N.C.` and parenthesised alternatives like `(G7)`, which are handled explicitly rather than guessed
at. Parsing suffixes would mean chasing 1,876 noisy vision-model spellings to reproduce a rendering
we do not want anyway.

OSMD 3.0.0 stays vendored and is still the renderer of record for **real notation** — the practice
shelf pages that already have MusicXML — where its `<kind>` vocabulary is not the bottleneck.

- *Alternatives considered:* VexFlow has good primitives but no MusicXML input. Verovio is LGPL-3 and
  needs a separate ~3.9 MB WASM. alphaTab is tab-first and needs an external font. abcjs renders ABC
  text only. MuseScore's CLI is a desktop binary and cannot run in the webview. Transposing by
  interval modulo 12 mis-spells enharmonics and was rejected outright.
- *Deliberate limit:* the transposed view is the chord sheet. The scanned page is a photograph of
  printed music in one key and cannot be re-keyed; the original page and its PDF download remain
  available beside it.

### D5 — Metronome is a hand-rolled Web Audio lookahead scheduler

`setInterval(scheduler, 25)` queues every beat falling within the next 100 ms using
`osc.start(nextNoteTime)`, with `nextNoteTime` accumulating `60/bpm` against `audioContext.currentTime`
(the hardware clock). This is the standard "two clocks" pattern and is drift-free. The accent is a
louder downbeat.

- *Alternatives considered:* WAAClock is the one well-liked small library but defaults to the
  deprecated `ScriptProcessorNode` and is stale. Tone.js is a whole framework against the no-build
  rule. Ten lines of scheduling beats a dependency here.

### D6 — Tuner is pitchy, gated on clarity

Vendored `pitchy` 4.1.0 (0BSD) with its single dependency `fft.js`, loaded as an ES module. It uses
the McLeod Pitch Method, which holds up on a harmonically rich horn. Frames come from an
`AnalyserNode` at `fftSize = 2048`; a reading is only shown when the returned `clarity` exceeds 0.9,
which is the difference between a tuner that works and one that lies. The microphone is opened with
`echoCancellation`, `noiseSuppression` and `autoGainControl` off, and released when the tuner stops.

- *Alternatives considered:* pitchfinder is unmaintained and its own README concedes YIN is
  occasionally wildly wrong. aubiojs and TarsosDSP wrap GPL-3 code. CREPE/tfjs needs model weights
  and adds latency for no benefit at this task.

### D7 — All app state lives in IndexedDB through idb

One small wrapper (`idb` 8.0.4, ISC, ~1.19 kB). Object stores: `practice` (the log, keyed by date),
`annotations` (highlights and notes, indexed by tune), and `maps` (bar→time maps and playback
preferences per recording). This is byte-identical in the browser and in the Tauri webview, so there
is exactly one code path.

- *Alternatives considered:* `localStorage` is synchronous, string-only and ~5 MB. `tauri-plugin-store`
  is Tauri-only and would force a second storage path for the browser.

### D8 — The audio file itself lives on disk behind the server

App state is small and structured, so it belongs in IndexedDB; an audio recording is a large blob
that the browser must be able to **range-request** in order to seek and loop. So the file is stored
in an `audio/` folder beside the app and streamed by a new route with byte-range support, while a
small IndexedDB record links a tune to its filename. One recording per tune; replacing it replaces
the file.

- *Alternatives considered:* storing the blob in IndexedDB works but duplicates large files inside
  the browser profile and gives up range requests, which makes seeking and looping janky. Storing a
  path the player typed breaks as soon as the file moves.

### D9 — Coach tools join the existing fixed surface

`COACH_TOOLS` and `window.Coach.act` each gain the same new names (play/pause, tempo, loop, sync,
transpose, metronome, tuner, log practice, read tracker, add annotation). The existing invariant is
kept: the two lists must agree, every declared tool has a `case`, and a tool reports only what is
true — with no audio attached, "play" says so rather than pretending.

### D10 — Desktop shell is Tauri 2 with the existing Python service as a sidecar

Tauri 2 builds macOS and Windows from one codebase with a native webview, and supports
`bundle.externalBin` sidecars on desktop. The existing FastAPI service is packaged with PyInstaller
and runs as that sidecar, so all 31 routes and the practice features keep working unchanged.

The five hard-coded data paths become configuration: each defaults to a folder inside the app's data
directory, overridable by environment variable. On first run the app imports the books, the Library
and the exercise shelves from the source location into that directory, reporting progress, and
resumable per item.

- *Alternatives considered:* rewriting the backend in Rust (`mupdf` or `pdfium-render`) is where the
  iOS work must eventually land, but doing it now would duplicate a working service for no desktop
  benefit. Loading a system Python is not self-contained. Shipping the whole library inside the
  installer fails on Windows (see Risks).
- *Consequence to flag:* PyInstaller cannot cross-compile, so the macOS and Windows packages must be
  built on their own operating systems.

## Risks / Trade-offs

- **[Windows installer size]** NSIS and WiX will not carry ~3 GB of packed data → the installer ships
  the application only; the books are imported on first run into the app data directory. This
  knowingly departs from the earlier "everything inside the installer" wish, in favour of an
  installer that actually builds.
- **[Updater replaces the bundle]** Tauri's updater replaces the whole bundle, so anything bundled is
  re-downloaded on every update → books live in app data, which the updater leaves alone. Enforced by
  a spec scenario.
- **[Cross-compilation]** PyInstaller cannot produce a Windows binary from macOS → each platform's
  sidecar is built on that platform; the build is scripted so both are reproducible.
- **[WSOLA quality at very slow tempos]** Below roughly 0.6× on dense music the stretch can smear →
  the slider bottoms out at 0.5×, and the SoundTouchJS worklet remains the documented escape hatch.
- **[Frame-accurate looping]** `currentTime` polling is ~16 ms → acceptable for practice; a
  Web Audio buffer path would be needed only if the loop had to be sample-exact, which was rejected
  in D1 because it breaks the pitch requirement.
- **[Bar geometry on scanned pages]** The server cannot tell where a bar is on a page image → the
  highlight uses player-marked bar boxes and states plainly when a page is unmarked.
- **[Disk]** Recordings are large and the volume is tight → one recording per tune, replaceable and
  deletable, with the size shown before import.
- **[IndexedDB can be cleared]** `clearAllBrowsingData` or a dev/prod origin change discards the
  store → identity and content live in the app data directory; only the small structured state is in
  IndexedDB, and the practice log is exportable.
- **[Machine-read changes]** `/api/harmony` output carries `source: "openai vision - machine read,
  check the chart"` → the transposed view keeps that label; a wrong chord read stays visibly wrong
  rather than being laundered into a confident-looking sheet.

## Migration Plan

Additive and revertible; no data is rewritten.

1. Vendor OSMD, pitchy/fft and idb under `static/vendor/`, pinned by version. No behaviour change.
2. Add the server routes (audio upload/stream/list/delete, chord→MusicXML) and the new coach tool
   names. Existing routes untouched.
3. Add the SPA features and the matching `window.Coach.act` cases.
4. Restart the LaunchAgent, run `test_app.py` (must print `ALL PASS`), then a Playwright pass at phone
   and desktop widths including a real audio round-trip.
5. Add the Tauri shell and the first-run importer once the web app is proven.

Rollback: revert `static/index.html` and `server.py`, delete `static/vendor/` and the Tauri folder.
Nothing the browser or the LaunchAgent persists is required by the old code.

## Open Questions

- Which exact recordings the owner will practise with, and whether any should be bundled later, is a
  content question that does not change this design (the pipeline takes any file the owner supplies).
- Whether the practice log should sync between the desktop app and a phone is deferred with iOS, not
  decided here.
