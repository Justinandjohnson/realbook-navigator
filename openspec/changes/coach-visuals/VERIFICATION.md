# Verification report — change `coach-visuals`

## 1. Platform

macOS on Apple silicon, `/opt/homebrew/bin/python3`, the live launch agent
`com.jjohnson.realbook` on port 8900 with `REALBOOK_HOME=/Users/jjohnson/Jazz`,
and the packaged window (Tauri/WKWebView). Nothing was run on Windows or through
a fresh installer.

## 2. What this change is

The coach told the player "on your alto sax that means the written notes would be
D, F#, A and C" and drew nothing. This change makes the picture exist and makes
drawing mandatory:

- **`arpeggio`** — a chord's tones one after another, each labelled root / 3rd /
  5th / 7th, in the player's written key.
- **`notes`** — an explicit list of written note names, drawn exactly as given
  and never transposed.
- An **ELI15 caption** on every chord and arpeggio picture.
- The picture is **prepended** to the reference pane, so a book page keeps its
  own text instead of being wiped.

## 3. What was proved

| Proof | Result |
|---|---|
| `openspec validate coach-visuals --strict` before code | valid |
| `arpeggio` of `C^7` for a C instrument | 200, 5131 b, labels root/3rd/5th/7th, caption present |
| `arpeggio` of `C^7` for `Eb` | 200, 5437 b, written **A4 C♯5 E5 G♯5**, caption names each degree |
| `notes` `D4 F#4 A4 C5` for `Eb` | 200, 4741 b, all four drawn as given (no transposition) |
| `chord` `F#-7` for `Eb` | 200, caption `D#-7 is 4 notes stacked: D♯4 (root), F♯4 (3rd), A♯4 (5th), C♯5 (7th).` |
| Bad chord / bad note / bad kind | three plain 400 sentences naming what to give instead |
| Browser 1280x800, book page open | `#sh-visual` first in `#sh-side`, SVG scaled to 516 px (no clipping, no overflow), reader text still present |
| Browser 402x874 | pane full width 447, SVG 419, no overflow, `errs: []` |
| `test_app.py` | `ALL PASS`, 0 FAIL, 63 coach tools, five new checks |

### The finding that changed the change

The coach in the report said an E flat alto sax should play `D, F#, A, C` for a
C major 7. That is the **B flat** transposition. An E flat horn reads a concert
Cmaj7 as **A C♯ E G♯** (a major sixth up), and the picture now draws exactly
that. So this change does not only add a picture — it removes a wrong
instruction: the coach is told never to transpose by hand, to pass the concert
symbol plus the instrument, and to repeat the picture's notes if the two ever
disagree.

## 4. What was NOT verified

- **No spoken turn was driven end to end.** The picture was proved by calling the
  coach's own action (`Coach.act('show_visual', …)`) and by the HTTP route. What
  was not proved is a live Realtime turn in which the model *chooses* to call
  `show_visual`: the instruction makes it a fault not to, but no real voice
  session was recorded to confirm compliance.
- **No real book page was read by the ear.** The reader page used in the browser
  check is *The Jazz Theory Book*, opened through Practice shelf → Theory.
- **The 1280x800 run saw one console `429`** from an unrelated reader prefetch;
  it is not produced by this change and the 402x874 run had `errs: []`.
- **Not through the installer.** The packaged `.app` still carries the previous
  build until the next release; the browser app serves `static/` from disk and
  the live server was restarted, so both live surfaces have it.
