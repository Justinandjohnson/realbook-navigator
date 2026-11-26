# Proposal

## Why

Today the app can *show* a chart but cannot help you *practise* it: nothing plays, nothing slows
down, you cannot change key, nothing remembers what you worked on, and there is no real
macOS/Windows application. The owner asked for the practice features that every working player
already expects — play a tune, loop one section, slow it down without the pitch dropping,
metronome, tuner, practise log, saved annotations — plus a real desktop app with the books inside,
and asked that each feature use the established best tool rather than a hand-rolled one.

## What Changes

- **Play the tune.** Load an audio file for a tune (the owner's own recording or play-along — the
  library contains no audio), then play/pause, seek, and drag a tempo slider that changes speed
  **without changing pitch**.
- **Loop any section.** Set an A→B loop by bar number, drag or the coach's voice; the loop is
  sample-accurate enough to be inaudible.
- **Loop follows the chart (optional).** While the loop plays, the bars being played are
  highlighted on the chart, driven by a per-bar time map you author once per recording. Off by
  default; one toggle turns it on.
- **Transpose.** Re-spell any tune's changes into another key, written correctly for the current
  instrument (C / Bb / Eb / bass clef), and render the result as a chord sheet.
- **Metronome.** Built in: tempo, beats per bar, accented downbeat.
- **Tuner.** Built in: chromatic, from the microphone, with a clarity gate so it does not lie about
  a note that is not there.
- **Practice tracker.** A local log of what you practised, streaks, and a "what should I play
  today" suggestion.
- **Annotate charts.** Highlight bars and attach notes to a chart page; they save and come back.
- **The coach can drive all of it.** Eight new coach tools, so the voice agent can start a loop,
  change tempo, transpose, open the metronome, start the tuner, and log practice.
- **Real apps.** A Tauri 2 application for macOS and Windows. **BREAKING** (packaging model): the
  Windows installer cannot carry the ~3 GB library, so the app ships small and imports the books
  into its own data folder on first run instead of baking them into the installer.

## Capabilities

### New Capabilities
- `tune-playback`: audio playback of a tune with tempo control, pitch-preserving time-stretch, and
  A→B section looping.
- `chart-sync`: the optional synchronised bar highlight on the chart, driven by an authored
  bar→time map.
- `chart-transpose`: re-spelling a tune's changes into another key for the current instrument.
- `practice-tools`: the built-in metronome and microphone tuner.
- `practice-tracker`: the local practice log, streaks and daily suggestion.
- `chart-annotations`: saved bar highlights and notes attached to a chart page.
- `coach-control`: coach tools that drive playback, looping, transposing, the metronome, the tuner,
  the tracker and annotations.
- `desktop-app`: the packaged macOS and Windows application and how it carries the books.

### Modified Capabilities
None — this is the project's first specification, so every capability above is new.

## Impact

- `RealBook-App/static/index.html` — audio element and transport, loop overlay and bar highlight,
  transpose view, metronome, tuner, tracker and annotation UI, and eight new `window.Coach.act`
  cases.
- `RealBook-App/server.py` — new routes for per-tune audio (upload / list / fetch), the per-bar time
  map (read / write), and chord→MusicXML for the transposed chord sheet, plus the new names in
  `COACH_TOOLS`.
- `RealBook-App/static/vendor/` — vendored and version-pinned, no build step: OpenSheetMusicDisplay
  3.0.0 (BSD-3), pitchy 4.1.0 + fft.js (0BSD), idb 8.0.4 (ISC).
- `RealBook-App/src-tauri/` — new Tauri 2 shell for macOS and Windows, app icons, and the first-run
  book import.
- Local data only: an `audio/` folder beside the app and an IndexedDB store in the browser profile /
  app data directory. **No new secrets**; the OpenAI and OpenRouter keys stay in the launchd plist
  and are supplied at runtime.
- iOS is explicitly **out of scope for this change** (the owner's instruction: iOS goes last).
