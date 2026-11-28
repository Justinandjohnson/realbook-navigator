# RealBook Navigator

A local practice app for jazz players. It puts the Real Book (Vol 1–2 and the New
Real Book Vol 1–3, for C, B♭, E♭ and bass clef) beside a practice library and a
voice coach. The library and practice data stay on this device. The optional voice coach sends speech to OpenAI, and the optional audio judge sends a selected recording for feedback.

```
/opt/homebrew/bin/python3 server.py      # then open http://127.0.0.1:8900
```

It normally runs as a LaunchAgent (`com.jjohnson.realbook`, port 8900):

```bash
launchctl kickstart -k gui/$(id -u)/com.jjohnson.realbook
```

`test_app.py` is an in-process test — it imports `server` and builds a `TestClient`
from it, so it resolves the data roots in its OWN environment. Run it with the
same environment the app runs with:

```bash
cd /Users/jjohnson/Jazz/RealBook-App
export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:REALBOOK_HOME" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
/opt/homebrew/bin/python3 test_app.py   # prints ALL PASS
```

Without `REALBOOK_HOME` the test falls back to the empty per-user data directory
and every data-backed check fails — that is the test's environment, not a broken
app.

The four tabs are **Find a tune**, **Jam essentials**, **Coach** and **Tools**.

---

## Practising along with a recording

The app ships **no audio**. You bring your own recording or playalong for a tune,
and the app keeps it for that tune on this machine.

1. Open a tune, press ⇩ to get its page PDF if you want it, and look at the
   transport at the bottom of the chart.
2. Press **＋ Add a recording** and pick a file. It is stored as that tune's
   recording (one per tune — adding another replaces it, and **⇄** swaps it).
3. **Play / pause** and the **scrubber** work as you would expect. Drag the
   scrubber, or tap it to jump.
4. **Tempo** slows the recording down or speeds it up from 0.5× to 1.5× **without
   changing the pitch**, so you can take a chorus at half speed and still hear
   the key it is in.
5. **Loop** a section: press **A** and **B** to mark the loop points while it
   plays, or just **drag across the scrubber** to select a span, or **type a bar
   range** in the box (for example `3-7` or `5`) and press Enter. The read-out
   next to it shows the loop in bars once a bar map exists.
6. **Delete** the recording with the ×, or replace it with **⇄**.

### Following the chart

With a recording attached you can make the printed page follow the music:

1. Press **Following the chart** to switch sync on. With no map yet it says so and
   offers to make one — it never highlights the wrong bar.
2. Press **Make a bar map**, then **tap the start of each bar on the page as you
   hear it**. Each tap records both the time and the place, so the bars are
   highlighted exactly where they are printed.
3. Press **Save** on the bar at the bottom. Sync switches on, and from then on the
   bar being played is highlighted as the recording plays — including inside a
   loop, and correctly at any tempo (the map is kept in media time, so slowing
   down does not move it).
4. **Map again** re-does it; **Delete map** forgets it. A map belongs to one page
   of one tune: turn the page and the app tells you the map was made on another
   page rather than guessing.

A bar map is also what lets you set a loop by **bar number** instead of seconds.

### Moving the changes to another key

The changes list beside the page is machine-read from the chart and says so. The
**Move to** box moves it: pick a key and the chord symbols are rewritten with the
right spelling (`E♭` up a fourth is `A♭`, not `G#`). Only the roots move — the
qualities are the book's own. The printed page itself is a photograph of the book
and stays exactly as printed, and the ⇩ PDF download is always the original.

Because the machine read was taken from the **E♭** edition, a tune opened on
another instrument is found by name in that edition; if it cannot be matched the
panel says so rather than showing another tune's chords.

---

## Metronome

Open the **Tools** tab.

- **Start / Stop**, or tap the tempo out with **Tap** and it follows your tapping.
- **＋ / −** and the slider set 40–240 BPM.
- **Beats per bar** (2–7) draws that many dots, and the first beat of the bar is
  accented and shown first. The dots light in time with the click.
- The click is scheduled on the audio clock, not on a browser timer, so it stays
  steady while the page is busy.

## Tuner

Also on the **Tools** tab.

1. Press **Start listening**. The browser asks for the microphone the first time.
2. Play a long note. The app shows the note name, how many cents sharp or flat
   you are, and the frequency; the needle sits still in the middle when you are
   in tune (within five cents it turns green).
3. **♭ / ♯** switches between flat and sharp names — flat by default, because a
   horn player reads B♭, E♭ and A♭.
4. **A = 440** is the reference; type another value if your group tunes elsewhere
   (A = 442, say).
5. Press **Stop** and the microphone is released.

The reading is shown only when the pitch detector is confident (clarity above
0.9), so room noise does not produce a note.

---

## Practice log

The third card on the **Tools** tab.

1. Open a tune and press **Log this tune** (or ask the coach to log it).
2. The **day streak** counts days in a row with at least one tune logged. A
   missed day ends the streak.
3. **What should I play today?** suggests tunes — ones you have already logged,
   core standards you have not, and something from your learning path — each with
   the reason for it.
4. **Export the log** writes a JSON file; **Import** merges one back in, day by
   day, so re-importing your own export changes nothing.

The log lives in this browser's own store (IndexedDB) — no account, no network.

## Writing on a chart

The ✏️ button on the chart.

- **Drag across the bars** to highlight them; with a bar map the highlight snaps
  to whole bars. Tap the × on a highlight to remove it.
- **Tap the page** to drop a note, type it and press Save. Tap a note pin to read
  it back, or to edit or delete it. This works whether or not marking mode is on.
- Marks belong to **one page of one tune**: page 41 never shows page 40's marks.

---

## Asking the coach

Choose your instrument in the **Coach** tab and start a lesson or resume a saved step. You can also use **Hold to talk** at the bottom of any screen. See [the coach guide](COACH.md) for the lesson, voice and recording workflows.
The coach can open tunes and scales, search the books, read a page or a bar of
notation, show fingerings, build a lesson or a song plan, and drive the practice
features above — play, slow down, loop by bar, follow the chart, transpose, run
the metronome and the tuner, read and add annotations, and read or add to the
practice log. Everything it says about a book is quoted from that book with its
page, and when it cannot do something — no recording yet, no bar map, no changes
read on that page — it says so rather than guessing.

---

## Notes

- **API keys.** Voice needs an OpenAI key and the turn gate needs an OpenRouter
  key. They are read at runtime from the environment, or from a `keys.json` next
  to `server.py`, or from `~/Library/Application Support/RealBook Navigator/keys.json`.
  They are never written into the source or into any build output — see
  *The desktop application → API keys* below, which shows the check.
- **Data.** The book PDFs live in `/Users/jjohnson/Jazz/RealBook-All` and
  `RealBook-Eb`, the practice library in `Library/` and the exercise shelves in
  `Exercises/`. Recordings live in `RealBook-App/audio/`.

---

## The desktop application

The same server and the same page also run as a real macOS application (and, from
the same code, a Windows one). The app embeds a PyInstaller build of `server.py`
as a sidecar and shows it in a native window, so there is still no JavaScript
build step: the window simply loads `http://127.0.0.1:<port>` from the sidecar.

Build it — on the platform you are building for, because neither PyInstaller nor
Tauri cross-compiles:

```bash
cd /Users/jjohnson/Jazz/RealBook-App
src-tauri/scripts/build-sidecar.sh    # FastAPI service -> a single-file binary
src-tauri/scripts/build-app.sh        # that binary + the app -> .app and .dmg
```

`build-app.sh` runs the sidecar build first if it is missing. The build venv must
be clean (exactly PyInstaller, PyMuPDF, FastAPI and uvicorn); building in a venv
that also sees a developer's whole site-packages drags in libraries the app never
uses and bloats the binary.

To open the same app in development instead, in a window Tauri builds itself:

```bash
cd /Users/jjohnson/Jazz/RealBook-App/src-tauri
REALBOOK_HOME=/Users/jjohnson/Jazz tauri dev
```

### Where the desktop app keeps things

`~/Library/Application Support/RealBook Navigator` holds the books, the library,
the exercise shelves, the render cache and your recordings; the window's own
store (IndexedDB — practice log, annotations, bar maps) lives in the webview's
data directory beside it. When `REALBOOK_HOME` is set, that folder is used
instead (which is how the LaunchAgent and the development command above point it
at `~/Jazz`).

### First run: the books are copied in

The installer is deliberately small — it does **not** carry the ~3 GB of PDFs,
because a Windows installer cannot. On first launch, when its own data folder is
still empty, the app shows a **Bringing your books in** panel: name the folder
that holds `RealBook-All`, `RealBook-Eb`, `Library` and `Exercises`, press
**Import books**, and it copies them in one part at a time, showing how far each
part has got.

- **Interrupted?** Starting again carries on where it stopped. A part already
  copied is left exactly as it is, and a file is written to `<name>.part` and
  renamed into place, so a half-copied PDF never looks whole.
- **Updated the app?** The program is replaced; your imported books, annotations,
  practice log and recordings stay where they are. A re-import over a folder that
  already holds the books rewrites nothing.
- You can name the folder without the panel by setting `REALBOOK_SOURCE`:

```bash
REALBOOK_SOURCE=/Users/jjohnson/Jazz open "/Applications/RealBook Navigator.app"
```

### API keys in the desktop app

The app ships **no** credentials, and the release build is checked for them. Keys
are supplied at runtime, and are read in this order (the first place that has a
value wins):

1. the environment (`OPENAI_API_KEY`, `OPENROUTER_API_KEY`);
2. `keys.json` beside `server.py` (development);
3. `~/Library/Application Support/RealBook Navigator/keys.json`, which is where a
   player on an installed app puts them:

```json
{ "OPENAI_API_KEY": "…", "OPENROUTER_API_KEY": "…" }
```

They are read into the process environment only, never logged and never returned
to a client. To prove a build carries none:

```bash
cd /Users/jjohnson/Jazz/RealBook-App
src-tauri/scripts/scan-for-secrets.sh \
  "src-tauri/target/release/bundle/macos/RealBook Navigator.app" \
  "src-tauri/binaries"
```

The script reads the live values from the LaunchAgent plist into a private,
never-printed pattern file and searches the given paths for them (and for any
`sk-…` token). It prints file names and counts only.
