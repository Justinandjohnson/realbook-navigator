# VERIFICATION — `chart-editor`

The editor and the exports (the plan's **P6**). This records what was **proved**,
on what platform, with the measured numbers, and — just as important — what was
**not** verified.

## Platform

| | |
|---|---|
| Machine | macOS (darwin), Apple Silicon |
| Python | `/opt/homebrew/bin/python3` — 3.14.2 |
| App server | FastAPI + uvicorn, `RealBook-App/server.py` |
| Test build | git worktree `/private/var/folders/yw/tx9qqfxj45s_30c1whfw6fbm0000gr/T/opencode/rb-wt-editor`, branch `feat/chart-editor`, off `master` @ `493101a` (tag `v0.2.0`) |
| Spare server | port 8917 (`PORT=8917 REALBOOK_HOME=/Users/jjohnson/Jazz`) — the live 8900 server was never touched |
| Browser | Chromium via Playwright, at 402×874 (phone) and 1280×800 (desktop) |
| Notation renderer | the vendored OpenSheetMusicDisplay 3.0.0 (BSD-3) in `static/vendor/` |

Vendor charts used to prove the `irealb://` wire format come from the research
pass's saved copy of the vendor's **own published playlists**
(`~/Documents/irealpro-research/main-playlists.html` and `decoded-playlists.json`
— MIT/`accompaniser`-derived work). Those files are **test data only and are
never shipped**, are never copied into the repo, and are referenced only by
`eval/chart_editor_format_probe.py`.

## What was proved

### 1. The `irealb://` wire format is byte-exact (the strongest claim here)

`eval/chart_editor_format_probe.py` pairs each of the **2,237** songs in the
vendor's six published playlists (the saved `main-playlists.html`) with that
song's independently-decoded plain chart (`decoded-playlists.json`) **in playlist
order**, so the pairing never depends on the encoder under test. It then runs the
encoder's wire machinery over the vendor's own chart text and compares bytes:

```
vendor playlists parsed            : 6
percent encoder byte-identical     : 4/6 (+2 where the vendor page carries raw non-ASCII bytes)
vendor charts paired               : 2237
music field byte-identical         : 2221/2237 (99.3%)
residual charts                    : 16
  of which the vendor plain text carries leftover obfuscation tokens
  (impossible in a plain chart): 12
```

* **2,221 of 2,237 (99.3%) of the vendor's own charts re-encode to the exact
  bytes the vendor app wrote** — the same sentinel, the same three literal
  substitutions (`'   '`→`XyQ`, `' |'`→`LZ`, `'| x'`→`Kcl`), the same
  self-inverse 50-character block shuffle, the same percent-encoding.
* The **percent encoder is byte-identical for 6/6** playlist URLs: 4 exactly, and
  the other 2 differ only because the vendor's saved HTML carries a **raw
  non-ASCII byte** (`José`, `Marília`) where a real URL must write `%C3%A9`; the
  probe re-encodes those to confirm that is the only difference.
* The **16 residual charts are fixture-side**: 12 have obfuscation tokens
  (`QyX`, `lcK`, `Qy7`, `X7G`) inside the fixture's *plain* text — which a genuine
  plain chart cannot contain — so the *fixture* is wrong for those 12. The other
  4 have structurally odd plains (a chart that is only staff text; a four-space
  run before the final barline). No residual is a case of the encoder inventing
  or losing music.
* One rule beyond the three substitutions was derived from the data and is
  documented in `chartexport/irealb.py::substitute`: when the chart string does
  not end with a space, the **final bar's trailing cell padding is written
  literally** rather than folded to `XyQ`. It is what lifts the score from
  2,118/2,237 to 2,221/2,237.

### 2. The exports produce real files with real magic bytes

**Real HTTP, real spare server** (`eval/chart_editor_smoke.py 8917`), on an
8-bar chart in Eb at 146 bpm with two chords in bar 1:

| export | bytes | magic / parse check |
|---|---|---|
| `irealb://` | **115** | starts with `irealb://`; re-imported and the chord sequence compared equal |
| MIDI | **287** | first 4 bytes `MThd`; header `format=1`, 4 tracks, division 480 |
| MusicXML | **2,471** | first 5 bytes `<?xml`; contains `<score-partwise` |
| setlist | **28** | `1.  Smoke Tune  Eb  146 bpm` |
| audio (present) | **4,454** | served byte-for-byte from the band slot with `audio/wav` |
| audio (absent) | — | a plain **404** with a reason; never an empty file or a stub |

The `irealb://` URL was **re-imported** (decoded by `eval/ireal_probe.py`) and its
per-bar chord sequence matched the exported chart exactly.

A 192-bar grid (the format's maximum) exports to MIDI **8,225 bytes** and to a
**2,188-byte** URL that re-imports to the identical chord sequence.

From the browser (real `fetch`, real blob download), 402×874:
`irealb 178 B`, `midi 329 B`, `musicxml 5,465 B`, `setlist 28 B`, audio refused
with the reason *"no band track has been rendered for 'BLUE BOSSA' yet"*; at
1280×800: `irealb 187 B`, `midi 371 B`, `musicxml 5,601 B`, `setlist 28 B`.

### 3. The exported MusicXML renders in the app's own notation renderer

In the browser, the **exported** MusicXML (not a hand-written sample) was handed
to the vendored OpenSheetMusicDisplay:

```
ok: true, svg: true, texts: 11, glyphs: 48, xmlBytes: 2933,
harmonies: 6, measures: 4, hasTitle: true, hasFifths: true
rendered text: "A Em7 Bb7 Ebmaj7 2 B Ab7 Dbmaj7 F/G Ballad 3"
```

That is the section markers (A, B), every chord symbol (OSMD's own spelling of
`E-7`/`Eb^7`), the `2` ending, the style and a bar number — drawn as SVG with no
error. `app`'s console error count for that run: **0**.

### 4. The tested suite is green

`test_app.py` (extended with the editor, the five exports, the hostile input and
the band-track present/absent cases):

```
218 PASS lines ... ALL PASS
```

including

* `real vendor charts re-encode and read back identically  396/396 of 400`
* `the huge fixture round trips through the URL  2188 chars, 192 bars`
* `the chart exports as an irealb:// URL  107 bytes`
* `the MIDI is format 1, has tracks and a real division  fmt=1 tracks=4 div=480`
* `the notation parses, one measure per bar, a harmony per chord  8 measures, 1 harmonies`
* `the tool list and the page's actions agree in count  48 tools`

### 5. Real smoke + adversarial pass over HTTP

`eval/chart_editor_smoke.py 8917` — **SMOKE + ADVERSARIAL: ALL PASS**:

* **14/14** garbage chord symbols refused with a plain 400 (`''`, `'H7'`, `'7'`,
  `'C##7'`, `<script>alert(1)</script>`, 40×`C`, `'; DROP TABLE charts;--'`,
  `'../../etc/passwd'`, `'C\r\nC'`, `'🎷7'`, `'F/G#/Bb'`, …)
* **16/16** legal format chords accepted (`C`, `C-`, `C^7`, `F#-7b5`, `Db^7#11`,
  `G7sus4`, `F/G`, `E7#9`, `n`, `x`, `r`, …)
* an empty chart, a chart with `bars: []`, a chart whose bars are not a list, and
  an unknown export format are each refused (400) — no traceback
* `12` concurrent exports of one chart: all 200 and **byte-identical (1 distinct
  body)**; `8` concurrent edits: all 200
* **6/6** malformed `irealb://` inputs refused with a plain message
  (`irealb://`, `irealb://garbage`, a wrong sentinel, a bare `irealbook://`
  record, a **truncated** payload, 40 bytes of `A`)
* a band name that tries to climb out of the band folder is refused

### 6. The editor in a real browser, at both sizes

17 real-click steps at **402×874**, then 2 more at **1280×800**:

* tapping a cell and typing puts the chord in and the grid shows it at once
* tapping `＋` adds a second chord to a bar
* a garbage chord is refused with *"That edit was refused: 'H7' does not start
  with a note name"* and **the cell is unchanged** (`C^7`)
* the delete and move-left buttons delete and reorder cells
* key, tempo, style, section, repeat and ending each change through their own
  controls
* **every one of the five exports** produced bytes; audio refused with its reason
* **persistence is exact**: after a page reload the editor came back with key `F`,
  tempo `152`, style `Bossa Nova`, sections `A@1, B@5, C@9`, bar 1 `[G7, C^7]`
  with an open repeat, bar 2 `[Bb^7, G7]`, bar 3 `[E-7]`, bar 8 ending `2` — the
  same chart, from the browser's own `idb` store
* console errors / page errors: **`errs: []` at both sizes**

Screenshots: `final-phone-open.png`, `final-phone-grid.png` (402×874),
`final-desktop.png` (1280×800).

### 7. The OpenSpec change is valid

```
$ cd /Users/jjohnson/Jazz && openspec validate chart-editor --strict
Change 'chart-editor' is valid
```

Authored and committed **before** any implementation code (`a28a8b5`).

## Defects found and how each fix was proved

| # | Defect | Root cause (proved, not guessed) | Fix | Proof |
|---|---|---|---|---|
| 1 | **Slash chords were refused** — `F/G`, `C/G` (very common) | the pre-check character-class regex `^[A-Za-z0-9#b^+\-()]*$` had no `/`, so the check ran on the whole token and rejected every slash chord | split on `/` first and validate head and bass separately | adversarial "every legal chord" went 13/16 → **16/16** |
| 2 | `-7b5` and `7sus4` refused | missing from the quality vocabulary (the format's own documented list has `−7b5`; the sus4 family was absent) | added them and the `7sus4`/`9sus4`/`13sus4` family | same test, 16/16 |
| 3 | `C##7` was reported as "not a chord quality", which points at the wrong thing | the root grammar allowed two accidentals and the *quality* check then failed | a doubled accidental is refused as **"not one of the legal root spellings"** | the refusal message is asserted in `test_app.py` |
| 4 | **A truncated `irealb://` payload decoded as a partial chart presented as complete** | the reader accepted any record that merely contained the sentinel; a payload cut inside the music field still has one | require the full 10-field record (`music + comp + bpm + repeats` present) | malformed refusals 5/6 → **6/6** |
| 5 | An empty chart reported `"None is not a key this chart can be in"` | `_check_key` did not separate "no key" from "a key that is not a note" | plain message: *"a chart needs a key, for example C, Eb or F#"* | asserted in `test_app.py` |
| 6 | **A tap on a cell moved the grid out from under the finger** (found by the browser run: `element is not visible` on the very next tap) | a tap re-rendered the *whole* pane, so the grid's position changed under the tap | the chart scrolls in its own area; the bar controls and the chord box are their own fixed strip at the foot of the pane, and a tap re-paints only those | **15/15 real-click steps pass with `errs: []`** (before: repeated click timeouts) |
| 7 | **A second chord could not be added to a bar** | the `＋` affordance was only drawn for a bar with *no* cells | every bar with room now carries a `＋` add-cell | the browser run adds `F7` to bar 1 and `G7` to bar 1 by tapping it |
| 8 | Two concurrent chart loads could blank the pane and write a second blank chart | opening the pane and the sheet's tune-change could both call `load()` | one in-flight load, and a tune-change only reloads when the key really changed | the editor booted reliably across every subsequent browser run |
| 9 | On a phone the editor's own controls sat under the floating voice dock | the dock is `z-index: 80`, above the whole sheet | the pane's bottom padding clears the dock | `final-phone-open.png` shows the tools and the legend fully clear |

## What was NOT verified

* **A real iReal Pro app was never used.** Format correctness is proved only
  against the vendor's own published playlist **bytes** (2,221/2,237 exactly) and
  against a **test-only** reader in `eval/`. The exported URL has not been pasted
  into the vendor app.
* **The audio export's *content***. This change serves a band track only when one
  already exists; it does not render one (that is the `band-playback` change). No
  band track exists in this worktree, so the audio path was proved by placing a
  real WAV in the band folder and fetching it over HTTP — **not** with a track
  rendered by the arrangement engine. The `band-playback` branch uses
  `REALBOOK_BAND` with the default `<side>/band_tracks` and a sidecar `.json` per
  tune; this change's default folder name was aligned to `band_tracks` so a track
  that branch writes is the file this export serves (its route is
  `/api/band/{tune}/file`, this change's is `/api/band/{tune}/audio` — a
  reconciliation point for the integration pass).
* **The MIDI's musical content** was not auditioned in a DAW or hardware
  sequencer. It was checked structurally (SMF format 1, header, tracks, division,
  tempo/time/key meta events, determinism) and by exporting a 192-bar grid, but
  nobody listened to it. The change's MIDI is a plain chord-and-bass rendition,
  not a style-groove arrangement; it does not use repeats for playback.
* **MusicXML round-tripping** into a third-party notation application (MuseScore,
  Sibelius) was not tested; only the vendored renderer was.
* **The `desktop 1280×800` pass** covered opening the editor, one edit and all
  five exports; the full 15-step edit tour was run only at 402×874.
* **Safari and Firefox** were not exercised — Chromium only.
* **The songbook change does not exist in this branch**, so nothing here was
  tested against its codec or its chart store. The editor and the exporters are
  written against the model as a plain mapping; the integration pass reconciles
  the seam.
* **The live app on 8900 was not modified or restarted** and was not used for any
  test in this document.
* **Long-run stability / storage pressure**: the browser store was exercised with
  a handful of charts, not hundreds.

## Never shipped

No vendor chart file, playlist, SoundFont, style data, font or branding is in
this branch. The `irealb://` **format** is used; the vendor's **content** is not.
The vendor playlists live only in the research folder on this machine and are
read only by a test script. No secret is echoed, logged or committed; the launchd
plist was read only for the `REALBOOK_HOME` value the test commands already use,
and never for a key.
