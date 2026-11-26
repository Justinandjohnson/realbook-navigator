# Verification

**Platform tested.** macOS (Darwin, arm64). `/opt/homebrew/bin/python3` (3.14).
OpenSpec CLI `1.13.2`. Spare server: `REALBOOK_HOME=/Users/jjohnson/Jazz PORT=8965
/opt/homebrew/bin/python3 server.py`, launched from this worktree. The live
LaunchAgent on `http://127.0.0.1:8900` was left running and untouched throughout
(checked `200` before and after). Browser: Playwright (Chromium) via the
Playwright MCP server.

**Branch.** `feat/solo-on-chart`, worktree
`/private/var/folders/yw/tx9qqfxj45s_30c1whfw6fbm0000gr/T/opencode/rb-wt-solochart`,
off `master` `779e270`.

## What was proved

### 1. The change validates, before and after the code
`cd <worktree> && openspec validate solo-on-chart --strict` printed
`Change 'solo-on-chart' is valid` **before any implementation file was written**
(the only files present were this change's own four), and again at the end. All
ten changes in the tree still validate under `--strict`.

### 2. The contract suite passes, with new checks
`REALBOOK_HOME`/`OPENAI_API_KEY`/`OPENROUTER_API_KEY` exported from
`~/Library/LaunchAgents/com.jjohnson.realbook.plist`; `python3 test_app.py`
printed **`ALL PASS`**, with the coach-tool count still **`52 tools`** (unchanged).
It now carries real checks for the new behaviour: a full-length take aligns to
the chart's own bars; the result names the tune and page; the notation has one
measure per grid bar; every grid cell is printed above the stave; the chords are
in the player's written key (a C instrument reads `G-7 …`, an E flat part reads
`E-7 …`); the written chords equal `/api/changes`'s; a `MA7` is drawn as a major
seventh; the aligned notes carry the chart's bar number; a take that does not fit
is refused, not squashed; a page with no grid says so with the reason; free time
says the alignment is approximate; an unreadable cell prints no harmony; a
non-note key and a non-numeric page answer honestly and do not 500.

### 3. A real end-to-end run over HTTP (spare port 8965)
The synthesised take generator `eval/solo_test_signal.py` (a Bb-major lick;
`expected_names()` → `F4 G4 A#4 C5 D5 C5 A#4 G4 F4`) was posted to the running
spare server with `X-Solo-Meta` naming **AUTUMN IN NEW YORK, book `rb1`, page 40**
— the cached grid `/api/grid/rb1/40` returns **32 bars / 54 cells / key `E flat` /
time `4/4`**.

**New result JSON keys:** `align`, `align_note`, `align_timing`, `grid`
(`{book, page, page_read, title, bars, key, time, source}`), `grid_bars`,
`take_bars`, `measures`, `harmonies`, `chords`.

| run | take | align | note count | measures vs grid_bars | harmonies |
|---|---|---|---|---|---|
| A | the default lick (`~3` bars) | `tempo` | 9 | 3 vs 32 → **refused**, no chords | 0 |
| B | a 32-bar take | `grid` | 128 | **32 vs 32** | **54** |
| C | the default lick, `rb1` p56 (no grid) | `tempo` | 9 | 3 vs — | 0 |
| D | a 32-bar take, **E flat** instrument | `grid` | 128 | 32 vs 32 | 54 |

- A's `align_note`: *"The chart for AUTUMN IN NEW YORK (rb1 page 40) has 32 bars
  but the take reads 3, so the tune's chords were not printed and the take was
  not squashed into the chart."* — the honest refusal required by the change.
- B's `align_note`: *"Aligned to AUTUMN IN NEW YORK (rb1 page 40): 32 bars,
  snapped to uniform bars from the take's tempo."*; `align_timing` =
  `"uniform bars from the take's tempo"`; `chords` = `["G-7","A-7","Bb6","C7","FMA7", …]`.
- D's `chords` = `["E-7","F#-7","G6","A7","DMA7", …]` — the E flat part reads the
  book's own spellings.
- C's `align_note`: *"No bar grid could be read for rb1 page 56 (the grid read is
  the E flat edition and 'SOLO SELFTEST' was not matched in it …), so the solo was
  laid out on a uniform grid from its tempo."*

### 4. A browser pass (Playwright), 402×874 and 1280×800
Driving the real UI — search `#q` → click the AUTUMN IN NEW YORK hit → open the
sheet → open the solo pane → a real take POSTed from the page → `Solo.present` →
`Solo.render` — at both sizes:

- `errs: []` (no `pageerror`, no console error) at both sizes.
- the OSMD `<svg>` renders (358 px wide at 402×874; 522 px at 1280×800).
- `#solo-align` reads *"Aligned to the chart: **AUTUMN IN NEW YORK · rb1 p40 ·
  32 bars · 54 chords above the stave.**"* — the pane names the grid.
- the pane title reads *"Your solo — AUTUMN IN NEW YORK"*.
- OSMD draws the changes above the stave, in its own notation: `Gm7 Am7 Bbmaj6 C7
  Fmaj7 Gm7 Am7 D7 …` (the correct F-major changes) — a screenshot is at
  `solo_on_chart_pane.png` in the session's scratch dir.

### 5. An adversarial pass and a concurrency check
`eval/solo_on_chart_adversarial.py` (added as a deliverable, in-process like the
other eval scripts, hermetic — it never calls the vision path) prints
**`ADVERSARIAL PASS`** (30 checks, exit 0). It covers: a full take aligns and all
54 cells print; the chords equal `/api/changes`; a take that does not fit is
refused, not squashed, and still notated; a page with no grid says so with the
reason; an unknown book is not gridded; free time says approximate; a key that is
not a key does not crash; a page that is not a number says so; a page far out of
range and below range, a key with a space, a nonsense tempo and beats and a mode
that is a lie all answer with a done take; an empty take, a 43-byte take, an
unknown instrument and non-JSON metadata are refused; a take at the wrong rate is
a plain sentence (not a traceback); white noise yields no invented chord. A
separate run against the **spare server over HTTP** reproduced the same and added
a run that a 32-bar take on a no-grid page is refused plainly and still notated.
Concurrency: **6 simultaneous takes completed in 0.3 s, 6 distinct ids, one
distinct result** (`count`/`align`/`measures`/`harmonies`/`align_note` identical);
a second run on the spare server used 6 threads over HTTP with the same outcome.

### 6. Secrets and the live system
`src-tauri/scripts/scan-for-secrets.sh` over the changed trees (`server.py`,
`static/`, `chartexport/`, `test_app.py`, `eval/`, `openspec/`) reported
**live-key matches 0, `sk-` token matches 0, keys.json/.env files 0** —
`RESULT: no API keys found in any scanned path.` The scan read the live values
from the plist and never printed them. No secret is added, echoed or shipped. The
live LaunchAgent on `:8900` answered `200` before and after; the spare server was
killed by exact PID.

### 7. One defect the adversarial pass found, fixed
A metadata `key` that is not a note name (e.g. `"%%% "`) reached
`_canonical_key` and raised `KeyError` → **HTTP 500** on `/api/solo/start`. This
was pre-existing, not introduced here; a one-line guard now returns `None` (the
solo prints in C) and two checks lock it. A non-numeric `page` was also
pre-coerced outside the handled error in the worker and produced `state: error`;
it now refuses with the plain sentence *"the page must be a number"* and still
notates the take.

## What was NOT verified

Stated plainly, so nothing is implied that was not measured:

1. **No real horn recording.** Every take is **synthesised** (`solo_test_signal.py`,
   a sine plus harmonics), exactly as the existing solo suite does. Real
   microphone audio — breath noise, articulation, bends, a real sax timbre — was
   not exercised.
2. **No fresh vision grid build inside the solo worker.** The alignment was
   proved against the **already-cached** grid for `rb1/40`, deliberately, so the
   suite stays hermetic. The end-to-end path where a take names a page that has a
   chord record but **no cached grid**, so the worker builds the grid through the
   vision path, was **not** run (that would cost real vision calls). `/api/grid`'s
   own build path is covered by the existing suite.
3. **Only one tune has a cached grid** (`rb1` page 40). The alignment against
   other tunes, books or pages was not verified against a real grid, because none
   is cached on this machine.
4. **The client bar-map timing path was not driven from a real mapped
   recording.** When the request carries a `bars` time list whose length matches
   the grid, the result's `align_timing` is `"the tune's bar map"`; that branch is
   covered by the existing `bars`-path test and by construction, but no browser
   run with a hand-mapped recording was made (there is no recording on this
   machine). Every E2E alignment used `"uniform bars from the take's tempo"`.
5. **The loop-region start bar is not honoured.** The alignment assumes the take
   begins at chart bar 1. A take recorded over an A→B loop is shorter than the
   chart and is therefore **refused** as a mismatch, not placed at the loop's bar.
   This is honest but is a limitation, and it was not designed around.
6. **Other instruments were not rendered in the browser.** The browser pass used
   a C instrument; the E flat part was proved at the API level. Bb, F and bass
   clef were proved only through `_grid_chord_cells` agreeing with `/api/changes`.
7. **OSMD's own spelling.** The rendered symbols are OSMD's notation (`Gm7`,
   `Bbmaj6`), not the server's string (`G-7`, `Bb6`); this is OSMD's normal
   behaviour and was confirmed visually, but the glyph mapping is OSMD's, not
   ours, and was not unit-tested.
8. **The take-read heuristic.** The number of bars a take reads is taken from the
   last note's end; a take whose performance stops early with trailing silence
   reads short, and is then refused as a mismatch. This is honest, but it means a
   player who records the whole tune and stops playing before the last bar may be
   refused.
9. **Performance.** The worker's added work (the grid read, on the cached grid) is
   fast, but a first-time vision grid build inside a take was not timed.
10. **Not a load test.** Concurrency was exercised at 6–8 simultaneous takes, not
    at load. **Not tested on Windows or Linux**; macOS only.
11. **The harmony placement within a measure** attaches each chord to the first
    note at or after its beat; a chord whose beat falls in a rest reads at the
    rest. All 54 cells of `rb1/40` were confirmed present and correct; a bar whose
    single chord sits past the last note onset was not separately exercised
    beyond the unit check that such a bar prints its harmony.

## Files

Added: `openspec/changes/solo-on-chart/` (`.openspec.yaml`, `proposal.md`,
`tasks.md`, `specs/solo-on-chart/spec.md`, `VERIFICATION.md`);
`RealBook-App/eval/solo_on_chart_adversarial.py`.

Changed: `RealBook-App/server.py` (the `_grid_read` helper both `/api/grid` and
the solo call; the alignment step; optional harmonies in the solo MusicXML
writer; the new result fields; `_canonical_key` guard);
`RealBook-App/chartexport/musicxml.py` (the machine-read seventh spellings in the
one harmony writer); `RealBook-App/static/index.html` (the pane's grid line);
`RealBook-App/test_app.py` (the new checks).

No dependency, no model, no licence and no secret changed. The vendored Basic
Pitch ONNX (`solo/nmp.onnx`, 230,444 b, Apache-2.0 © 2022 Spotify AB) is
unchanged.
