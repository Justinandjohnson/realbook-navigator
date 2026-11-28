---
name: jazz-coach
description: Analyzes video or audio clips of the user playing jazz saxophone (gigs, jam sessions, practice) and returns a frank, timestamped coaching report - what sounds good, bad, could be better, what is unique, tone, solos note by note with links to famous players' licks, gear upgrades and a practice plan. Use when the user shares or pastes a clip of their own playing and asks for feedback, "analyze my playing", "how did I sound", "coach me on this gig", "what licks am I playing", or "what should I practice".
---

# Jazz Coach

Run the bundled pipeline on the user's clip, then deliver and discuss the report. The pipeline works in six steps:
1. Gemini 4 Argon (through OpenRouter) listens in chunks, twice each, with a researched jazz rubric.
2. librosa measures the hard numbers.
3. Demucs isolates the saxophone from the band.
4. Pitch tracking turns the sax line into notes.
5. Phrases are matched against the Weimar Jazz Database (456 transcribed solos by major players).
6. Argon analyzes the lines and writes the coaching report.

## 1. Find the clip

- Locate the attached file. Uploads usually land in `/mnt/user-data/uploads/`; otherwise use the path the user gives. Video (mov, mp4) and audio (m4a, wav, mp3, aiff, flac) both work. Never ask the user to convert anything.
- If several clips are attached, run each one separately unless they are parts of one gig. In that case, join them first with `ffmpeg -f concat`.

## 2. Check setup (silently)

- Run `which ffmpeg ffprobe` and `python3 -c "import requests, librosa, soundfile, torch, demucs"`. Install whatever is missing:
  - `pip install requests librosa soundfile demucs` (add `--break-system-packages` if pip refuses)
  - CPU PyTorch on Linux: `pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu`. On a Mac, plain `pip install torch torchaudio` works.
  - ffmpeg: `apt-get install -y ffmpeg` or `brew install ffmpeg`.
- If torch or Demucs won't install, add `--no-stems`. The report still works, minus the note-by-note section. If librosa won't install, add `--no-measure --no-stems`.
- The first run downloads the Demucs model (~55 MB) and the Weimar Jazz Database (~42 MB) into `~/.cache`. Later runs reuse them.
- The OpenRouter key comes from `$OPENROUTER_API_KEY`, `~/.config/jazz-coach/openrouter_key`, or `--key-file`. If none exists, ask the user for a key once. Pass it only as an environment variable on the command (`OPENROUTER_API_KEY=... python3 ...`). Never write it into the report, notes or any file in their folders. Save it to `~/.config/jazz-coach/openrouter_key` only if they ask you to remember it.

## 3. Gather context (ask once, all together, only what's unknown)

- **Who they are in the band:** instrument (alto/tenor/soprano/bari), and which horn is theirs if there are several. This becomes `--me` and `--sax`.
- **The tune names:** pass them as `--tune "Autumn Leaves"`, or for several tunes `--tune "Autumn Leaves, then Blue Bossa"`. Tune names let the line analysis judge notes against the real chord changes. If unknown, skip it, and the model will infer the key and say how confident it is.
- **The changes and form:** once you know the tune, get its real changes (see "Use the RealBook app" below) and pass `--changes-file changes.json`. If the tune isn't in the books or the app isn't reachable, look up its bars per chorus (a web search for the lead sheet or a published analysis) and pass `--form-bars N`. Never rely on the models' memory of a tune's form or changes.
- **The tempo:** if the player knows the count-off tempo, pass `--tempo N` (otherwise the measured tempo and its half/double are tried).
- **A vocalist?** Pass `--singer` if the band has one, so the vocal stem isn't treated as sax.
- **Gear:** horn, mouthpiece (model, tip opening), reeds (brand, cut, strength), ligature, mic or amp, and how the clip was recorded. Use `references/gear-template.md` as the checklist. Write their answers to `gear.txt` in the working directory and pass `--gear gear.txt`. If they skip it, run without it.
- Use anything already known from the conversation or memory instead of asking again.

## Use the RealBook app (when its tools are present)

This plugin ships a bridge to the user's RealBook Navigator app (Real Book Vol 1-2 and New Real Book 1-3, with machine-read chord changes, a practice player, and lesson plans). Its tools are named `realbook_*`; in a cloud session they may carry a prefix such as `mcp__remote-devices__...realbook_changes`. Use ToolSearch for "realbook" if they aren't loaded. The app runs on the user's Mac at `127.0.0.1:8900`, so the cloud shell can't reach it; only these tools can.

- **Edition:** alto and bari read the `Eb` books, tenor and soprano `Bb`, anyone else `C`.
- **Getting the changes for a run:**
  1. `realbook_find_tune` with the tune name. If several books have it (e.g. "Yes or No" in RB1 and "Yes and No" in NRB1), prefer the one the user plays from, else the first hit.
  2. `realbook_chart_image` for that page, and `realbook_changes` for the machine-read chord list.
  3. Read the page and write a bar-by-bar layout to `changes.json`, following `references/changes-format.md`: count bars line by line, unroll repeats, endings and D.S. Check the chord spellings against the machine read, but trust the image. Tell the user the form you read (e.g. "AABA, 14+14+16+14 = 58 bars").
  4. Run with `--changes-file changes.json`. The bar total becomes the form, so skip `--form-bars`.
  The coach then tests whether the solo's notes pin down where the bars fall. The result (`supported`, `leaning` or `not provable`) decides whether the report may name the chord under a timestamp.
- **If a realbook tool says it can't reach the app:** tell the user once ("RealBook Navigator isn't running on your Mac") and carry on without it, using a web search for the form.
- **After the report, offer once:** "Want me to put this recording on Yes or No in your RealBook app, so you can slow it down and loop it?" To do it, the file has to be on the Mac:
  1. Use the original path if the user gave one.
  2. Otherwise, with device file tools (`device_commit_files`), write the extracted `work/source.wav`, or a compressed copy made with ffmpeg, into a connected folder.
  3. Call `realbook_attach_recording(title, file_path)`. It refuses to replace an existing recording until the user says yes (`replace=true`).
- **Practice plans:** build them on the app. Use `realbook_song_plan(title, part)` for the tune or a part such as "bridge", and `realbook_lesson_plan(key)` for a key (e.g. a jam in F minor). Use `realbook_jam_essentials` and `realbook_curriculum` for what to learn next. Point the user to the app's features by name: Find a tune, ＋ Add a recording, Tempo 0.5×, Loop by bars, Make a bar map, Tools tab tuner and metronome, Log this tune. `realbook_status` lists the app's own coach tools, so check it for newer features (e.g. band playback) before saying something isn't there.
- **Driving the app live:** `realbook_do(tool, args)` and `realbook_do_steps(steps)` run the app's own coach actions on the open window, e.g. open the tune, slow it to 0.75×, loop the bridge, start the metronome or band, pin a note to the chart, log practice. `realbook_actions` lists them all with their arguments. This needs the app's remote control (feat/claude-remote, merged) and an open window. Use it to set up practice straight from the report: "want me to open Yes or No at 0.75× and loop the bridge?"
- **Daily lessons and drills:** use the `jazz-teacher` skill. The app can run graded drills by itself (`run_drill`, `run_lesson`), so after a report, offer a drill on the top fix.
- **Any other app data:** `realbook_api_endpoints` lists everything the running app exposes, and `realbook_api_get` reads any of it.
- Never edit the app's files. The bridge only talks to the running app, using the app's own fixed menu of actions.

## 4. Run it

```bash
python3 "${CLAUDE_PLUGIN_ROOT:-<skill-dir>}/skills/jazz-coach/scripts/jazz_coach.py" "<clip>" \
  --me "tenor sax, only horn, quartet with piano/bass/drums" --sax tenor \
  --tune "Autumn Leaves" --changes-file changes.json --gear gear.txt --out "<clip-name>_coach"
```

- If `${CLAUDE_PLUGIN_ROOT}` is unset (for example in Codex), use this skill's own folder: `scripts/jazz_coach.py` sits next to this file.
- Defaults: 2 listening passes per 5-minute chunk. Sax isolation covers only the sections where the listening pass found sax heads and solos, capped at 20 minutes (`--max-stem-min`).
- Timing: Demucs on a laptop CPU runs at about 2–3x real time, so 10 minutes of solos means roughly 20–30 extra minutes. On long gigs, run in the background and tell the user the rough wait.
- Cost: about $0.10–0.15 per short clip with the note layer, and still around a dollar or less for a full set.
- On the last line, the script prints JSON with the report path, cost and duration.
- Error prefixes: `REQUEST_REJECTED` means OpenRouter refused the request itself (show the user the message). `NO_KEY` means ask for a key. `NO_CREDITS` means tell the user to add credits at openrouter.ai/settings/credits (audio needs at least $0.50 in balance). `BAD_KEY` means ask for a new key. Don't retry those yourself.

## 5. Deliver

- The run also writes `report.html`: one self-contained styled page. It has a timeline of the whole recording (loudness, sax heads and solos, a pin per comment), an audio player (full band or isolated sax) that every timestamp seeks, colour-coded sections, confidence and dimension badges, filters, and the raw transcription. This page is the deliverable.
  - If an Artifact tool is available (e.g. `mcp__claude-artifacts__publish_files`), publish `report.html` as the artifact's `index.html`, titled "<tune or clip name> coaching report", with icon "music". The tool won't attach files under `/tmp`, so copy the page into the working directory first. Don't edit the page by hand. To change it, rerun `python3 scripts/render_report.py <out_dir>`.
  - Otherwise, send `report.html` as a file (it opens in any browser). In Codex, give the file path.
  - If it's missing (the log says "styled HTML report skipped"), run `render_report.py <out_dir>` yourself, and fall back to sending `coaching_report.md` only if that fails.
- The page opens with "By the numbers": code-computed charts from `sax_notes.json` and `solo_matches.json`. It shows which Weimar Jazz Database solos the phrases match (player, tune, chord, how close), the players echoed most, register use, tuning per long note, busyness and loudness over time, phrasing and space, intervals and pitch use. Use these files for follow-up questions about numbers.
- The page has a Full detail / ELI15 switch. ELI15 (`coaching_report_eli15.md`) is a plain-language rewrite with a "Try this" step on every point and a "Words to know" glossary. If the user asks for things simpler, point them to the ELI15 switch, or answer follow-ups at that level.
- Read `coaching_report.md` for the content; the note-by-note section is appended after the main report.
- In chat, give a short summary, each point with timestamps:
  - the verdict
  - the top 2 strengths
  - the top 2 fixes
  - the most interesting link to a famous player's line, if there is one
  - one gear note
- Don't paste the whole report.
- Note the cost on one line.

## 6. Follow-up questions

Answer from these files: `coaching_report.md`, `listening_notes.md` (raw per-pass notes), `measurements.md`, `solo_lines.md` (the raw transcription with corpus matches), `solo_lines_analysis.md`, `chart_facts.md` (the real changes and the bar-alignment verdict) and `harmony_fit.json` (the alignment numbers). Judge and explain with `references/jazz_listening_guide.md`, the same rubric the models used. Read it before answering any "why is that good/bad" question. Keep these honesty rules:
- Treat claims from a single listening pass as "possible", and say so.
- Name the chord under a timestamp only as far as `harmony_fit.json` allows. When it's `supported`, say "likely". When it's `leaning`, say "possible". When it's `not provable` or missing, don't name it, even when asked. In that case, explain that the notes don't pin the bars down, and talk about the tune's chords in general instead.
- When explaining theory to this user, start from note names and the piano. Chord symbols, numbers and "ii-V" need a plain explanation the first time they appear.
- Use the measured tempo and dynamics over any model's guess. Intonation from the isolated stem is solid evidence; full-mix pitch numbers are weak.
- The transcription can miss very short ornaments and occasionally add a bleed note. Trust patterns over single notes.
- A corpus match means the line shares an interval shape with that solo: "exact" or "1 note different", and "common vocabulary" or "rare". It does not mean the player copied it.
- Tone advice is directional, because the models hear downsampled audio. Gear changes should be tested cheaply (reeds first) before buying.
- To dig into one moment in more depth, cut that section with ffmpeg and run the script on just that piece.

## After a report: one visual, then a drill

Don't paste the report text into chat. Summarise it as ONE visual: a timeline of the clip with 6 pins, the 3 keepers (cool colour, ✓) and the 3 fixes (warm colour, !), each pin labelled with its timestamp and 2–4 words ("0:54 patient opening", "1:17 high B♭ flat"). Under it, at most 4 lines of chat. Then offer a drill on the top fix, run in RealBook (run_drill or run_lesson), and send the full report file only if he asks.
