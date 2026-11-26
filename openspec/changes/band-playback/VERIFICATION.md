# VERIFICATION — `band-playback`

What the band actually does, on what machine, with the numbers that prove it — and,
plainly, what was **not** verified.

## Platform

- macOS **Darwin 25.2.0**, arm64 (Apple Silicon, `jjohnson-MacBook-Pro`).
- Python **3.14.2** (`/opt/homebrew/bin/python3`, arm64). Node **v22.22.0** (vendoring only).
- OpenSpec CLI **1.13.2**.
- Browser automation: Playwright (Chromium), against a **spare server on port 8916**
  (`REALBOOK_HOME=/Users/jjohnson/Jazz`). The live 8900 server was never touched (it was
  confirmed still answering `HTTP 200` afterwards).
- Branch `feat/band-playback`, worktree
  `/private/var/folders/yw/tx9qqfxj45s_30c1whfw6fbm0000gr/T/opencode/rb-wt-band`
  (created from `master` @ `493101a`).

## What was PROVED

### The arrangement engine (grid + style → MIDI), server-side

- A 12-bar blues fixture at 160 BPM 4/4 renders to **2553 bytes**, a Standard MIDI File
  `MThd`, **format 1**, **5 tracks** (conductor, harmony, bass, drums, click), **480 ticks
  per quarter**, tempo meta **160.0 BPM**. The engine call is **1.39 ms**.
- **Deterministic**: the same grid, style, options and seed produce **byte-identical** MIDI
  and an equal bar map; a different seed differs but stays valid. **20 concurrent**
  arrangements were byte-identical.
- **Computed bar map**: `[0.0, 1.5, 3.0, 4.5, 6.0, …]` — one entry per bar, spaced by the
  bar length the tempo implies (1.5 s at 160 BPM). Nobody tapped it.
- **Fills** land only in the final / repeat-end bar (bar 12: 10 drum notes vs bar 1: 7).
- **Six styles** offered, each with a tempo and a feel: `swing-medium, swing-up, ballad,
  bossa, samba, waltz`.

### The synth (offline render to a WAV), browser-side

- `spessasynth_core` **4.4.12** renders the arrangement **offline** to a WAV in the
  browser — no second transport, no `AudioWorklet`, no `OfflineAudioContext` playback.
- **Real render timings** on this machine: an 18-second tune rendered in **757 ms** and
  **1013 ms** wall (arrange + synth + upload) on two runs.
- **The served WAV** (`GET /api/band/{tune}/file`): **3,572,144 bytes**, `RIFF`/`WAVE`,
  **44100 Hz, stereo, 16-bit**, data length 3,572,100 bytes, **peak 32766**,
  **RMS −16.1 dB** — measured from the actual bytes, and definitively not silent.
  Duration 20.25 s (the 18 s tune plus a render tail).
- A second run (Bossa Nova, 2 choruses, +2 semitones/chorus, +10 BPM/chorus, 2-bar
  count-in, A4 415) produced a **6,030,404-byte** WAV with **24** map bars.

### "Play with the band" — the existing Player really takes over

Driven through the real UI (search → open BLUE BOSSA → band panel → play), with the
`songbook` grid route stood in for by the fixture grid at the network layer:

- A band track rendered and **played**: the transport clock advanced **1.51 s → 2.92 s**
  (desktop) and **1.39 s → 2.59 s** (phone). `window.Player.recording` true, `sync` true,
  `preservesPitch` true, `src` ending `blue-bossa/file`, duration 20.25 s.
- The **A→B loop by bars** on the *generated* track: `set_loop {from:3,to:5}` →
  `a = 3.0 s, b = 7.5 s` (bars 3–5 at 1.5 s/bar); jumping playback to 8.0 s **wrapped to
  3.63 s**, back inside the loop.
- The **pitch-preserving slow-down**: `setSpeed(0.6)` → `playbackRate 0.6`,
  `preservesPitch true`.
- The **chart-follow highlight** drew (`#sh-syncbox` `display:block`, width 25% = one bar of
  four).
- The **bar map the browser held** was `[0, 1.5, 3, 4.5, 6]` — identical to the engine's
  computed times, written into the existing `maps` IndexedDB store.
- **Phone (402×874) and desktop (1280×800)**: the panel opens (on a phone it slides up as a
  sheet, `position:absolute`), a band plays, and `errs: []` at **both** sizes.

### The band slot is separate — the recording is never touched

- A user recording was written for a tune, a band track was then written for the *same*
  tune, and the recording's **sha256 was unchanged** while `/api/audio/{tune}` still
  reported it present. `/api/band/{tune}/file` returns the WAV and
  `/api/audio/{tune}/file` returns the recording — two different files on two routes.
- The band file endpoint answers **Range** requests (`206`, byte range honoured).
- Both `test_app.py` (ALL PASS, including "46 tools" and every band check) and the
  adversarial script (`ALL PASS (adversarial)`) are green.

### The coach tools

`play_band`, `set_style`, `set_tempo`, `count_in` are in `COACH_TOOLS` (count **42 → 46**)
and in `window.Coach.act`, and `read_screen` carries the band state. Proved in the browser:
`set_style bossa` → ok; `set_style nirvana` → refused with the list; `set_tempo 200` → ok;
`set_tempo 9999` → refused; `count_in 2` → ok; `count_in 5` → refused; `play_band` →
`{ok:true, bars:24}`.

## The synth and the bank — pinned, with licences

| Piece | Version | Licence | Pin |
|---|---|---|---|
| `spessasynth_core` | **4.4.12** | **Apache-2.0** (© 2026 Spessasus) | sha256 `bb1b9194…38fd688` (the 833,189-byte bundle) |
| GeneralUser GS (`GeneralUserGS.sf3`) | **2.0.x**, the SF3 bundled with SpessaSynth | **GeneralUser GS License v2.0** (permissive; ScanCode `generaluser-gs-2.0`) | sha256 `e2ed326f…9797bc66c` (8,423,728 bytes) |
| `fflate` (bundled) | 0.8.3 | MIT | — |
| `stb-vorbis` (bundled) | 0.0.8 | Apache-2.0 | — |
| `esbuild` (build-time only) | 0.28.1 | MIT | — |

> The change brief called SpessaSynth "MIT"; the **current upstream README and
> `package.json` say Apache-2.0**, which is what is recorded here. Either way it is on the
> permitted list. The method was chosen from primary sources (the upstream repos and the
> npm registry), not memory: `spessasynth_core` is the engine that does **offline**
> synthesis in pure TypeScript with no Web Audio requirement, which is exactly why the
> no-build SPA can render a track on the main thread. Server-side rendering in Python was
> rejected because no permissively licensed (MIT/Apache/BSD) SF2 renderer exists for it —
> the alternatives are LGPL (FluidSynth bindings), which the plan forbids.

Provenance, versions, sizes, checksums and the reproducible bundle script
(`build_spessasynth.sh`) are in `RealBook-App/static/vendor/README.md`. All licence texts
are vendored beside the files. **No iReal Pro SoundFont, style data, Real Drums audio, font
or branding is present** (asserted in `test_app.py`).

## Defects found, and how the fix was proved

1. **Chorus times were priced with the wrong bar length.** The first cut computed a bar's
   start time as `count_in + (chorusIndex*nBars + barIndex) * (this chorus's bar length)`,
   so a later, faster chorus moved *earlier* bars backwards. A test caught it as
   `chorus-2 bar −0.1299 s`. **Fix:** precompute each chorus's own start time and add
   `barIndex * thisChorusBarLength`. **Proved** by `test_app.py` now asserting chorus-3's
   bar (1.3636 s) is shorter than chorus-1's (1.5000 s), and by the browser run reading
   `[0, 1.5, 3, …]`.
2. **The band store collided with the `band/` package.** `_BAND` defaulted to `_SIDE/band`,
   i.e. the same directory as the Python engine — band tracks would have been written in
   among the source. **Fix:** renamed to `band_tracks/` (and gitignored). **Proved** by
   `test_app.py` ("the band folder is left clean") and the 8916 server writing tracks to
   `band_tracks/`.
3. **The panel re-render wiped the status line.** `play()` set "Playing the band…" and then
   called `renderPanel()`, which reset `#band-status` to its default text, so the user never
   saw the confirmation. **Fix:** set the status after the re-render; and if the browser
   blocks the automatic start, say "press ▶ to play" rather than pretending. **Proved** by
   the browser run reading status `"Playing the band — 12 bars in Medium Swing at 160 BPM."`
4. **A non-numeric A4 defaulted silently.** `arrange(a4="x")` returned 440 Hz with no
   complaint. **Fix:** `A4` (and the whole-number options) are now validated and refused
   with a plain `ArrangeError`. **Proved** by `eval/band_adversarial.py`.
5. **Integer coercion raised a bare `ValueError`.** `choruses="abc"` reached Python's `int()`
   and raised a raw traceback instead of a plain refusal. **Fix:** an `_as_int` helper that
   raises `ArrangeError`. **Proved** by `eval/band_adversarial.py`.

## Fixture provenance and licensing

The engine is tested only with **our own** fixture chart (`eval/band_fixtures.py`,
`eval/fixtures/blues_f.json`) — a twelve-bar blues we wrote. No vendor chart, playlist,
style pack or SoundFont is used as test data, and the fixture is not a vendor asset. In the
live app the engine is fed by the `songbook` grid route, which is a separate change.

## What was NOT verified

- **The background render is not truly off the main thread.** `spessasynth_core`'s offline
  example runs on the main thread, and so does this implementation: for the ~20 s track
  above the render took ~0.8–1.0 s, during which the UI is not threadsafe-busy but is doing
  work. A long (e.g. 96-bar, multi-chorus) track was not timed for UI jank.
- **The exact page geometry of the chart-follow highlight.** Because the `songbook` grid
  route is a parallel change, the browser test supplied the grid at the network layer. The
  bar map's `x,y` are placed from the grid's `rows-of-four` contract, which the `songbook`
  proposal says it shares with the scan; the *exact* placement of the highlight on a real
  scanned page is **not** verified here and is the integration pass's job. The map's
  **times** (the load-bearing part for the loop) *are* verified exactly.
- **The `songbook` interface itself.** The engine is written against the documented model
  (`{key, minor, style, tempo, time, sections[], bars[]}`; bars carry `cells[]`). If the
  delivered route differs in a field name, the client's small `normaliseGrid` seam and the
  integration pass reconcile it. The route did not exist on this branch, so it was never
  called for real.
- **Audio fidelity against iReal.** This proves a *credible* band in six styles, not a match
  of iReal's 90 hand-tuned styles or its custom samples. Nothing about "sounding like iReal"
  was measured.
- **Every browser/GPU/OS combination.** Only Chromium via Playwright on this one machine
  (desktop 1280×800 and phone 402×874). Firefox/Safari and the packaged Tauri app were not
  exercised.
- **The `.sf3` SF3 vorbis decode path under memory pressure.** The bank is 8.0 MB and is
  re-parsed on each render; that was measured only in the happy path.
- **Count-in "Click 1 = Keynote"** (sounding the root on the first click, per the report)
  was **not** implemented — the count-in is plain woodblock clicks; the first is accented.
- **Repeat unrolling.** The engine renders the form once per chorus; it does **not** unroll
  a chart's `repeat` markers into a second pass. Fills still target repeat-end bars.
