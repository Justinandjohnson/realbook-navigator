# jazz-coach

Releases: `Justinandjohnson/jjohnson-plugins` (auto-published from this folder).

Paste a clip of yourself playing jazz sax and get a frank, timestamped coaching report.

## Install

```sh
claude plugin marketplace add Justinandjohnson/realbook-navigator
claude plugin install jazz-coach@realbook
```

```sh
codex plugin marketplace add Justinandjohnson/realbook-navigator
codex plugin add jazz-coach@realbook
```

## When to use this, and when to open the app

The app and this plugin are the same teacher with different hands.

| You want to | Use |
|---|---|
| Play, see the chart, talk to the coach, record a take and be judged | **the app** — [realbook.lyokoandco.com](https://realbook.lyokoandco.com) |
| Have an agent read a tune's changes, plan a week, or explain a take in writing | **this plugin** |
| Have Claude open the tune on your screen, run the drill, grade the try | **both** — the plugin drives the app's window |
| Work on a machine with nothing installed | **this plugin** — it reads the public app |

By default the bridge reads the public app at `https://realbook.lyokoandco.com`: 1517
standards, the changes read off the printed page in your instrument's edition, the practice
library as text, and a lesson plan from your checkpoint. Everything that *reads* works from
anywhere.

Set `REALBOOK_URL=http://127.0.0.1:8900` (and install the Mac app) to also drive a window on
your own machine: `realbook_open`, `realbook_do`, `realbook_do_steps` and
`realbook_attach_recording` only make sense there — against the public app they say so
plainly rather than failing strangely, and a recording is never uploaded to somebody else's
machine.

**What you get:**
- a verdict
- what sounds good, what sounds bad and what could be better, all with timestamps
- what's unique about your playing
- tone, time and solo upgrades
- **your solo lines note by note:** harmony, the devices you use, recurring ideas, and which famous solos your lines echo
- gear suggestions based on your setup
- how the band supported you
- a 4-week practice plan

**The report page:** every run produces `report.html`, a styled, self-contained page. It opens with **At a glance** (the verdict, top keepers and fixes, and strengths vs fixes by area). Each observation is its own card: play buttons and tags on top, a where-in-the-song strip, a bold headline, short paragraphs, and a green **Try this** box. It also has a timeline of the recording with a pin for every comment, a built-in player (full band or isolated sax) that jumps to any timestamp you tap, colour-coded sections (keep / fix / could be better / unique), confidence and dimension badges, filters, a **By the numbers** section (which famous solos your phrases match and the players you echo most, register use, tuning on every long note, busyness and loudness over time, phrasing and space, interval and note-choice profiles), an **ELI15 switch** (the whole report in plain words, a "Try this" step on every point, and a glossary), and the raw transcription. In Claude it's published as an artifact.

**How it works:**
1. **Listen.** Gemini 4 Argon (through OpenRouter) listens in 5-minute chunks, twice each. Only observations both passes agree on count as solid.
2. **Measure.** Code measures tempo and dynamics.
3. **Isolate the sax.** Demucs (`htdemucs_6s`) separates the band. There's no dedicated sax stem, but with piano and guitar pulled out, the sax lands in "other" (plus "vocals", where sax often leaks).
4. **Transcribe.** Pitch tracking turns the isolated sax into notes, along with per-note intonation.
5. **Match licks.** Phrases are compared by interval shape against the [Weimar Jazz Database](https://jazzomat.hfm-weimar.de/), 456 transcribed solos (ODbL), allowing for one missed note.
6. **Analyze.** Argon reads the notes, not the audio, for the harmony and vocabulary analysis. Language models are far more accurate on written notes than on raw audio. Then it writes the full report while hearing the recording.

**How it judges:** both prompts load `references/jazz_listening_guide.md`, a rubric built from jazz festival adjudication sheets, sax tone pedagogy, and swing timing research. Every point carries a timestamp, a dimension tag, the evidence, and a confidence word.

**Test results** (synthetic band mix with a known sax line):
- Transcription from the isolated stem: 37 of 37 notes correct. From the full mix without separation: 0 of 37.
- A Charlie Parker "Donna Lee" phrase, played over the band, was traced back to that solo even though the tracker missed two fast ornament notes.
- 20 out of 20 random phrases correctly matched nothing.

Real recordings will be harder than these tests: expect some piano bleed and missed ornaments.

## The app teaches by itself (new in 0.9.0)
- **Drills in RealBook Navigator** (branch `feat/claude-remote`):
  1. Show what to play as notation he can hear.
  2. Count in and record N bars.
  3. Transcribe with Basic Pitch and grade against note, bar and beat targets.
  4. Show the take with a ✓ or ✗ per check.
  5. Repeat hands-free until it passes.
  Lessons chain drills. Coach actions: `run_drill`, `run_lesson`, `drill_status`, `stop_drill`, `last_take`. Results go to `/api/drill/log`.
- **The teacher writes every lesson as a drill plan:** `skills/jazz-teacher/references/drill-format.md` and the Drive guide v2.
- **Tested in headless Chromium,** with a synthetic sax fed in as the microphone:
  - a correct take passes ("D#5 at bar 2, beat 1.3");
  - a take that stays on E fails ("heard E5 there").
  The app's `test_app.py` gives 292 passes; the only failures are the same 6 page-of-music checks that fail on Linux on master too.

## Daily teacher and live app control (since 0.8.0)

- **`jazz-teacher` skill:**
  - Daily 30-minute lessons with placement, a 4-week plan and Sunday check-ins.
  - The record lives in a Google Drive folder, "Jazz Coach (Claude)", so Claude Duet can write each 9 AM lesson and the Mac session can run it and log it.
  - The Drive connector can't edit files, so every update is a new dated file.
- **Live control:**
  - `realbook_do`, `realbook_do_steps` and `realbook_actions` run RealBook Navigator's own 61 coach actions on the open window.
  - The audio ones are included: `judge_take` (the app's ear hears the take and returns a verdict), `separate_stems` (split a finished take into parts on this Mac and report each level), `hear_chords` (name the changes of a finished take bar by bar, in the player's written key), `last_take`, `run_drill`/`run_lesson`, `tuner`, `metronome`, `play_band`, `play_tune`, and `save_lesson_checkpoint` so the app remembers where the player got to.
  - This needs the app's `feat/claude-remote` branch: a command queue, an SSE stream to the page, `Coach.act`, and 10 new tests.
- **Tested on a Linux test machine with a real headless browser,** running the actual app and books: open tune, read changes, count-in, metronome, log practice, practice log, what-to-play, and refusing an unknown action.
- **The app's `test_app.py`:** same results as master plus 10 new passes. The 6 failures, in the sheet-music reader, also happen on untouched master on Linux.

## RealBook Navigator bridge (since 0.7.0)
The plugin includes a small MCP server, `realbook`, that connects Claude to the RealBook Navigator app on your Mac (`http://127.0.0.1:8900`). It uses only the Python standard library and talks to the app over HTTP, so it never touches the app's files, and work on the app can carry on while you use it.

What Claude can do with it:
- **Find a tune** in Real Book 1–2 and New Real Book 1–3, in any edition (alto reads E♭).
- **Read a tune's changes:** the app's machine-read chords, plus the printed page as an image, so Claude can write a bar-by-bar layout.
- **Judge your solo against the real changes:** pass `--changes-file`. A bar-alignment test then decides whether the report may say which chord a moment falls on:
  - **supported:** yes, as "likely"
  - **leaning:** only as "possible"
  - **not provable:** never
- **Put a gig recording on a tune in the app** for slow-down, loops and bar maps. It always asks before replacing an existing recording.
- **Pull the app's lesson plans:** for a tune or part of it, for a key, the jam-essentials list, and the curriculum.
- **Run the audio itself, on the open window:** judge a finished take by listening to it, separate its parts, name its chords, start the tuner or the metronome, play the tune or the band, and record where the player got to.
- **Read any other endpoint the app has.** New app features show up without changing the plugin.

Tested against a sandboxed copy of the app, with its own cache and audio folders: all 17 tools work, and so do the error paths (app not running, wrong file type, path outside `/api/`, replace guard). The alignment test was checked with three controls:
- A chord-tone solo was found at the right downbeat.
- A solo with half its notes replaced by random in-key notes was also found.
- Random notes in the right key gave a false "leaning" in 1 of 10 trials and never a false "supported".

The bar layout format is in `skills/jazz-coach/references/changes-format.md`. To point the bridge somewhere else, set `REALBOOK_URL` in `.mcp.json`.

## Requirements
- An OpenRouter API key with at least $0.50 of credits (audio requests require it), as `OPENROUTER_API_KEY` or in `~/.config/jazz-coach/openrouter_key`.
- `ffmpeg`, plus Python 3 with `requests librosa soundfile torch demucs`. Claude installs what's missing. Without torch/Demucs, run with `--no-stems`.
- The first run downloads the Demucs model (~55 MB) and the Weimar Jazz Database (~42 MB) into `~/.cache`.

## Use in Codex
Two steps, once:

1. Register the same MCP server. Append to `~/.codex/config.toml`:

```toml
[mcp_servers.realbook]
command = "/opt/homebrew/bin/python3"
args = ["/absolute/path/to/realbook-jazz-coach/plugin/mcp/realbook_mcp.py"]
startup_timeout_sec = 30.0
tool_timeout_sec = 300.0

[mcp_servers.realbook.env]
REALBOOK_URL = "http://127.0.0.1:8900"
```

2. Copy `skills/jazz-coach/` to `~/.codex/skills/jazz-coach/` and restart Codex.

The skill's own model calls are unchanged; what Codex gains is the 17 `realbook_*` tools, so it can read the app, drive the open window and run the same lessons Claude can.

## Run by hand
```
python3 skills/jazz-coach/scripts/jazz_coach.py clip.mov --me "tenor sax, quartet" --sax tenor --tune "Autumn Leaves" --gear gear.txt
python3 skills/jazz-coach/scripts/jazz_coach.py gig.mov --me "alto sax, quintet" --sax alto --changes-file yes_or_no.json --tempo 215
```

Weimar Jazz Database: Pfleiderer et al. (2017), *Inside the Jazzomat*, released under the Open Data Commons ODbL.
