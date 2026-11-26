# Proposal — `band-playback`

## Why

The app can already show a tune, transpose it and play back a recording the player
brought — with a real transport: pitch-preserving slow-down, an A→B loop, a computed
bar map, chart-follow highlight, coach tools and a practice log. What it cannot do is
**be the band**. That is the one thing iReal Pro has that we do not, and it is the reason
to practise against the app instead of a backing track someone else recorded.

iReal is four things: a chord grid, a rule engine that turns the grid into MIDI, a
synth, and a library. We own the hard parts of the *product* already. Three pieces are
genuinely new, and of those the `songbook` change already builds the first:

| iReal subsystem | We already own | Missing here |
|---|---|---|
| Bar-gridded chord model | Machine-read chords + interval-correct transposer | **`songbook`** builds the grid — this change consumes it as an interface |
| Arrangement engine (styles) | Nothing | The engine (small, pure logic) and our own style content |
| Synth + sound bank | A full audio transport (`preservesPitch` speed, A→B loop, computed bar map, chart follow) | A synth (vendor **SpessaSynth**) and a free SF2/SF3 |
| Playing the band | The whole player | Nothing — render the band to a file and hand it to the player we already built |

**The trick that avoids a rewrite, and the architectural decision this change honours:
the band is rendered to an audio FILE, not played by a second transport.** We generate
MIDI from the grid, render it offline through a vendored synthesizer, and POST the WAV
to a **separate route namespace** (`/api/band/...`) so the player's own `/api/audio/{tune}`
recording is *never* overwritten. From that moment the existing `Player` takes over —
the A→B loop, the pitch-preserving slow-down, the chart-follow highlight, the coach tools
and the practice log all keep working with **no new transport** — and because *we*
generated the track, every bar's time is known exactly, so the **bar map is computed,
not hand-tapped**.

The five deliverables of the plan are **P3** (the arrangement engine), **P4** (the synth
and "Play with the band") and **P5** (practice baked into the track): per-chorus
auto-transpose, auto tempo-increase, a mix panel, count-in and A4 tuning. This change is
those three phases and nothing else. It does **not** build the grid, the editor, the
exporters or transcription.

## What Changes

- **The arrangement engine** (`RealBook-App/band/`): a bar-gridded chart plus one of our
  own styles becomes a **Standard MIDI File** — harmony, bass, drums and click on separate
  tracks — together with an **exact, computed bar map** (one start time in seconds per
  rendered bar). It is **deterministic for a fixed seed**. Six styles, honestly done:
  Medium Swing, Up-Tempo Swing, Ballad, Bossa Nova, Samba and Jazz Waltz — each with its
  own tempo, time signature, feel and rhythm/groove/voicing maps. Fills are emitted only
  into repeat-end and final barlines, never single barlines.
- **The engine is defined against the `songbook` model as a plain interface** — the chart
  dict `{key, minor, style, tempo, time, sections[], bars[]}`, each bar
  `{section, cells[], repeat, ending, final, rehearsal}`, each cell `{beat, chord}`. This
  change does **not** implement `songbook` and does **not** depend on its files existing;
  it is tested with a tiny fixture grid in `eval/`, and the integration pass reconciles any
  small model difference.
- **The synth** (`RealBook-App/static/vendor/`): the arrangement is rendered **offline in
  the browser** to a WAV by **`spessasynth_core`** (Apache-2.0, pinned) playing a
  permissively licensed SoundFont bank (**GeneralUser GS**, GeneralUser GS License v2.0,
  pinned with its checksum). One synth, pinned, no fallback. Only MIT/Apache/BSD/owner-free
  pieces ship.
- **A band slot** (`/api/band/...` in `server.py`): a separate namespace and a separate
  directory for the rendered track, so `/api/audio/{tune}` and the player's own recording
  are never touched. The computed bar map rides with the track and is written into the
  existing bar-map store, so the transport can name bars.
- **The existing `Player` takes over** via one minimal seam (mirroring the solo feature's
  `Player.playUrl`): the band hands the player a URL and its computed map; the loop, the
  speed and the highlight maths are the ones already in the app, unchanged.
- **The practice options** (P5) are engine options plus a small panel: per-chorus
  auto-transpose, auto tempo-increase per chorus, a mix panel (mute bass / drums), a
  count-in, and A4 tuning (415–466 Hz).
- **Four new coach tools** — `play_band`, `set_style`, `set_tempo`, `count_in` — added to
  `COACH_TOOLS` in `server.py` and to the `case '…':` labels in `window.Coach.act` in
  `static/index.html`, with the tool-count assertion in `test_app.py` updated.

## Capabilities

### New Capabilities

- `arrangement-engine`: turn a bar-gridded chart and one of our own styles into a Standard
  MIDI File and an exact, computed bar map, deterministically, with our own style content.
- `band-synth`: render the arranged MIDI offline in the browser to a WAV through a single
  vendored, permissively licensed synthesizer and SoundFont, both pinned.
- `band-slot`: store and serve the rendered band track in its own route namespace and
  directory, never overwriting the player's own recording, carrying the computed bar map.
- `band-practice`: the per-chorus auto-transpose, auto tempo-increase, mix panel, count-in
  and A4 tuning that turn the track into a practice track.
- `band-coach-tools`: the coach can play the band and set its style, tempo and count-in.

### Modified Capabilities

None. Every existing route, record and view is untouched; the coach tool menu and the
player transport are *extended* (four tools added; one seam added beside `playUrl`), and
that is recorded in Impact. There is no existing OpenSpec capability whose text changes.

## Impact

- **New:** `RealBook-App/band/` (the engine: `arrange.py`, `styles.py`, `chords.py`,
  `midi.py`, `README.md`), `RealBook-App/static/vendor/spessasynth_core.min.js` and its
  `LICENSE`/provenance notes, `RealBook-App/static/vendor/GeneralUserGS.sf3` and its
  licence, `RealBook-App/eval/band_*` test scripts and the fixture grid,
  `openspec/changes/band-playback/**`.
- **Modified:** `RealBook-App/server.py` (the `/api/band/...` routes and the four new
  `COACH_TOOLS` entries); `RealBook-App/static/index.html` (the band panel, the `Player`
  seam, the four `window.Coach.act` cases, the module import of the vendored synth, and
  the band state in `read_screen`); `RealBook-App/test_app.py` (the tool-count assertion
  raised from 42 to 46, plus the engine, slot and adversarial tests).
- **New dependencies:** `spessasynth_core` (Apache-2.0) and a SoundFont bank under the
  GeneralUser GS License v2.0 (a permissive licence that permits use, modification and
  redistribution). No copyleft. No CDN: both are vendored and served from the app.
- **Never shipped:** iReal's SoundFont ("iReal Sounds"), their style data, their Real
  Drums audio, community chart files, their fonts or their branding. We ship our own
  style content and a freely licensed bank.
- **No secret is added.** The OpenAI and OpenRouter keys stay in the launchd plist and are
  supplied at runtime.
