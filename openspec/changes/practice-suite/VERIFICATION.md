# Verification report — change `practice-suite`

What was actually exercised, on which platform, and what was not. Every claim below
names the evidence it comes from. Where something could not be checked here, it says so
plainly rather than implying it was.

The app under test is **RealBook Navigator** at `/Users/jjohnson/Jazz/RealBook-App`
(`server.py` = FastAPI + uvicorn + PyMuPDF; `static/index.html` = a vanilla-JS single
page app with no build step). It runs locally on port 8900.

## 1. Platforms

| Platform | Covered here? | How |
|---|---|---|
| macOS — the web app in a real browser engine | **Yes** | Playwright (Chromium), phone 402×874 and desktop 1280×800 |
| macOS — iPhone-sized layout | **Yes** | the same Playwright phone runs at 402×874, plus earlier iPhone 16 Pro Simulator screenshots (Safari, iOS 18.5) |
| macOS — the desktop application bundle (Tauri 2) | **Partially** — see §5 |
| Windows | **No** | not built or run on this machine |
| iOS app | **No** | deliberately last, by the owner's instruction |

## 2. Server and API

The suite `test_app.py` covers every route, and prints `ALL PASS`.

* **All 41 coach tools** agree with the client: `GET /api/coach/tools` and the
  `case '…':` list in `static/index.html` are identical, both ways (`diff` empty).
* **Audio** (`POST /api/audio/{tune}`, `GET`, `GET …/file`, `DELETE`): a real file
  round-trips byte-for-byte; a `Range: bytes=0-99` request answers **206** with
  `content-range: bytes 0-99/4100`; a second upload replaces the first, leaving exactly
  one file; an empty body is `400`; a hostile `X-File-Name` cannot escape the folder.
* **Changes / transpose** (`GET /api/changes/{book}/{page}`): with no parameters the
  chords are byte-identical to `/api/harmony` and `moved` is `false`; `?key=Bb` moves and
  re-spells them; `?instrument=Eb` keeps the book's own; a bad instrument is `400`; an
  unmatched tune title is a `404` that says the chord read is the E♭ edition.

**Every route, hit live** after a LaunchAgent restart (came up in 5 s): `/` 205 405 b,
`/api/index` 969, `/api/search?q=autumn` 4225, `/api/chart/Eb/rb1/40` **447 844 (a real
page PNG)**, `/api/chart/C/rb1/46` 209 460, `/api/pdf/Eb/rb1/40` 66 029, `/api/tracks`,
`/api/jam`, `/api/exercises`, `/api/exercise/contents|find|chart`, `/api/library/search`,
`/api/library/page`, `/api/fingering` and `/api/fingering/Eb4`, `/api/harmony`,
`/api/changes` (plain, `?key=`, `?instrument=&title=`), `/api/keydrill`, `/api/plan`,
`/api/creators`, `/api/creator/John%20Coltrane`, `/api/songplan`, `/api/coach/scales |
curriculum | tools | status`, `/api/audio/zzz-none`, and the static vendor/icon/manifest
files — **all 200 with real data**. The only non-200 is `/api/changes/rb1/1` → `404`,
a page the read covered but found no chords: the by-design refusal, which the UI and the
coach both pass on honestly.

## 3. The practice features (phone 402×874 and desktop 1280×800, `errs: []` at both)

* **Playback and speed** — the recording plays (`ct 0.633`, `dur 6`); `preservesPitch`
  and `webkitPreservesPitch` are true at rate 0.5, so slowing down does not move the pitch.
* **A→B loop** — set in seconds, by **dragging the scrubber**, or by **typing a bar
  range** (`3-7`); it snaps to whole bars when the page has a bar map and reads back
  `bars 3–6`. With `setLoop(1,3,true)` at 0.5× media time ran 1.02 → 2.96 and
  **wrapped `2.96->1.02`** on the phone and `2.98->1.03` on desktop — it keeps wrapping
  after a speed change, which is what the change requires.
* **Following the chart** — off by default; with no map it says so and offers to make
  one; a player-authored map highlights the bar being heard and stays correct at any
  tempo because the map is written in media time; a map made on one page never lights up
  another page.
* **Transpose** — the chord line moves and re-spells by interval (`E-7 …` → in B♭
  `A-7 | B-7 | C6 | D7 | GMA7 …`), the printed page and its ⇩ PDF download stay exactly as
  printed, and the machine-read label stays visible. On an E♭ instrument, asking for
  concert F correctly moves nothing (the E♭ book is written in D, which sounds as F).
* **Metronome** — runs off the audio clock; the beat dot cycles 0→1→2→3
  (`seq '0001112233300011222333'` at 240 BPM), the first beat is accented, beats-per-bar
  2–7, and Tap sets a tempo.
* **Tuner** — a real `sawtooth` tone fed through a real `MediaStream` reads `Eb4`,
  `311.1 Hz`, in-tune; the ♭/♯ spelling flips; `eval/test_tuner_pitch.mjs` separately
  proves the pitch engine on 8 named notes at two sample rates and that the clarity gate
  rejects silence and noise.
* **Practice log** — logging a tune starts a 1-day streak and survives a full page
  reload; the streak is verified against seeded dates (`[today,−1,−2,−3] → 4`,
  `[today,−2,−3] → 1`, `[−3] → 0`, `[−1,−2] → 2`); "what should I play today" returns
  suggestions each with a reason; export fires a real download and re-importing it
  restores the same state.
* **Annotations** — dragging highlights bars (snapping to whole bars when a map exists),
  tapping adds a note, a pin reads without entering marking mode, edit and delete
  round-trip, and page 41 shows none of page 40's marks.
* **The coach drives all of it** — `play_tune`, `stop_playback`, `set_speed`, `set_loop`
  (bars or seconds), `follow_chart`, `map_bars`, `transpose_chart`, `metronome`, `tuner`,
  `log_practice`, `practice_log`, `what_to_play`, `read_annotations`, `note_chart`,
  `highlight_bars`, `clear_annotations` were each called through `window.Coach.act`.

## 4. Adversarial pass

Every failure mode was exercised and each answers with a clean sentence, not a traceback:

* a non-audio file uploaded as a recording → the player says **"That file could not be
  played in this browser."**
* a zero-length upload → `400 'empty upload'`; a 210 MB body → `413` in 0.55 s
* hostile tune keys (`a..b`, `a/b`, `..%2Fevil`, `%20`, a 96-character key) → `400`/`404`
* a loop whose end is before its start → an honest refusal
* a bar loop on a recording that never loaded → **"The recording could not be loaded, so
  its bars cannot be looped."**, loop left untouched
* a bar range past the last bar → clamps to the last real bar
* transpose on a page with no machine-read changes → **"There is no machine-read changes
  list for this page, so it cannot be moved."**

Three defects were found this way and fixed: a loop that fell back to a zero-length
recording (`dur > 0` is now required), a transpose that reported success on a page with
no changes (it now reads the chord line specifically), and an idb write whose arguments
were in the wrong order so a bar map had never actually been saved.

## 5. The desktop application (Tauri 2)

Built and verified; the evidence is in the change's tasks 11.1–11.5.

- **The shell.** `RealBook-App/src-tauri/` is a Tauri 2 app (`tauri = "=2.11.1"`, `tauri-plugin-shell`, `tauri-build`, pinned exactly, with `[workspace] resolver = "3"` + `rust-version = "1.87"` so cargo's MSRV-aware resolver picks a 1.87-compatible crate set). `build.frontendDist` points at `../static`, so there is still **no JavaScript build step**; `src/main.rs` picks a free port (8910–8990), starts the sidecar, waits up to 60 s for it to answer, navigates a hidden window to it and shows it, and kills the sidecar on exit.
- **`tauri dev`.** Opened the app; `ps` showed `target/debug/realbook-navigator` with its child `target/debug/realbook-server` carrying `PORT=8910`; `GET /` and `GET /api/index` both returned 200 from 8910. The interface matches the browser: port 8910's `index.html` and port 8900's were **byte-identical, 211,788 bytes each** (`cmp`), and the two `/api/index` summaries were identical.
- **The sidecar.** PyInstaller one-file, 42.2 MB, `Mach-O 64-bit executable arm64`, `otool -L` showing only `libSystem` and `libz` — **no external Python**. Built in a clean venv (PyInstaller 6.22.3 + pymupdf + fastapi + uvicorn only; an earlier attempt against Homebrew site-packages dragged in `torch`, `pandas`, `scipy`, `boto3`).
- **No system Python in play.** Run with `PATH=/usr/bin:/bin` (so no Homebrew, no `python3` on the path): `/api/index` → 200 (`total=1517`), `/api/chart/Eb/rb1/40?dpi=170` → **200, 484,109 bytes, PNG magic**, `/api/pdf/Eb/rb1/40` → 200 `%PDF-`, `/api/search?q=autumn` → 25 hits, and `pgrep python` showed the sidecar spawned none. Repeated against the packaged `RealBook Navigator.app` with the same result.
- **First-run import.** `importer.py` copies `RealBook-All`, `RealBook-Eb`, `Library` and `Exercises` into the data directory with a per-item record in `import_state.json`, a `.part`→rename write per file, and a same-size skip that makes a re-run cheap. Verified against the real 4,333-file / 3.24 GB source: interrupted at 15/2109 files of `RealBook-All` (121.9/832.0 MB) and **resumed** on restart, finishing all four items (2109/832.0 MB, 32/125.7 MB, 2071/42.3 MB, 121/2241.4 MB); a re-run over the populated directory finished with **988 watched files and 0 mtime changes** and left a player-added file untouched. 21 adversarial checks pass.
- **Secrets.** `src-tauri/scripts/scan-for-secrets.sh` searched the live key values (read into a mode-600 pattern file, never printed) plus any `sk-…` token. The `.app`, its embedded sidecar and the sidecar's own runtime extraction directory each scored **0 / 0 / 0**. The only `sk-` hits in the tree were 2 in Rust compiler artifacts; `pyi-archive_viewer -r` found 993 entries and no secret entry. Keys are read at runtime from the environment, `keys.json` beside `server.py`, or `~/Library/Application Support/RealBook Navigator/keys.json`.
- **The app icon is the chosen mark.** The owner picked **B · Night Horn** after the first build; the icon was regenerated from it (`tauri icon branding/night-horn/night-horn-app-icon.png`) and both bundles rebuilt. The shipped bundle's `icon.icns` is byte-identical to the regenerated source.

## 6. What was NOT verified

* **Windows** — no package was built or run.
* **iOS** — no app was built or run; the owner asked for it to be last.
* **Physical iPhone** — the earlier iPhone checks were on the Simulator, not hardware.
* **Voice audio end to end** — the coach's realtime voice transport needs a microphone
  and an OpenAI key; the tool surface and the server-side credential mint were verified,
  the spoken round trip was not.
* **A long practice session** — nothing was left running for hours, so nothing here
  speaks to endurance or memory over time.

## 7. Running the checks yourself

```bash
cd /Users/jjohnson/Jazz/RealBook-App
export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:REALBOOK_HOME" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
/opt/homebrew/bin/python3 test_app.py          # must print ALL PASS
node eval/test_tuner_pitch.mjs                 # the tuner's pitch engine
/opt/homebrew/bin/python3 eval/test_changes_transpose.py   # 24,014,100 chord moves
```

`test_app.py` imports the server in-process, so it needs the same environment the app
runs with — in particular `REALBOOK_HOME`. Without it the server falls back to the
(empty) per-user data directory and every data-backed check fails; that is the test's
environment, not a broken app.
