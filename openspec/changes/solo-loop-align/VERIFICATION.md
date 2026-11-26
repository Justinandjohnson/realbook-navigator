# Verification report — change `solo-loop-align`

## 1. Platform

macOS on Apple silicon (`aarch64-apple-darwin`), the only platform this app is
built and run on. Nothing was run on Windows or Linux; there is no hosted runner.
All commands use `/opt/homebrew/bin/python3` (`/usr/local/bin/python3` is broken
in this environment). The live app is the launch agent `com.jjohnson.realbook`
on port **8900** with `REALBOOK_HOME=/Users/jjohnson/Jazz`.

## 2. The defect this change fixes (measured, not an impression)

Before the fix, `static/index.html`'s solo send (`finishRec`) cut the take to the
loop region with `takeAsWav(blob, region)` but still sent the WHOLE page's bar
times (`bars: m.map(b => b.t)`) and `loop: region` — a pair of SECONDS that
`server.py` stored and never read. `_solo_align` did
`take_bars = len(bars) if bars else _take_measures(...)` and refused when
`take_bars != n_bars`.

So on a 32-bar chart an 8-bar loop take reported `take_bars = 32`: the counts
agreed, nothing was refused, and the take was silently notated on the tune's
bars 1-8 with bars 1-8's chords printed above it. When the counts happened to
disagree it was refused as a mismatch. The loop's start bar was never honoured,
and because the take's own read (`_take_measures`) looks only at audible notes, a
take that ended in trailing silence read short and was refused.

## 3. What the fix does (one method, no fallback)

**Server (`RealBook-App/server.py`, `_solo_align`).** The loop is now read from
`rec["loop"]` as 1-based chart bar numbers. When a loop is present and inside the
grid: `span = to - from + 1`; the loop's own bar times are the snap times (or a
uniform grid from the tempo when their length does not match the span); the
written measures are the looped bars; the printed changes are those bars' changes
moved by the same three helpers `/api/changes` uses (`_detect_key` →
`_changes_move` → `_shift_symbol`), keyed relative to the loop start. The
declared loop span is the take's length authority, so a take that stops early is
aligned rather than refused; only a take that reads PAST the loop is refused. An
out-of-range, inverted or non-numeric loop is refused with a plain sentence.
`_solo_run` and `GET /api/solo/result/{id}` carry `loop_from`/`loop_to`.

**Page (`RealBook-App/static/index.html`).** `finishRec` computes the loop's
first and last chart bar from the page's own bar times and sends them as chart
bar numbers, with the loop's bar times rebased to the take's start
(`region.a`). `showAlign` names the bars in the pane.

## 4. What was proved, with the measurements

**Server, over real HTTP (spare server on port 8965, script
`/private/var/folders/…/T/opencode/loop_align_proof.py`):**

| take | loop | result |
|---|---|---|
| ~5 s, 9 notes | `{from:9,to:16}`, loop's rebased bar times | `align="grid"`, `grid_bars=32`, `take_bars=3`, `measures=8`, `loop_from=9`, `loop_to=16`, `harmonies=15`; `chords` begins `Bb6, C7` (bar 9 moved E♭→C, NOT bar 1's `G-7`) |
| ~9 bars | `{from:9,to:16}` | refused: `"The loop covers 8 bars (bars 9-16) but the take plays for about 9, so it was not squashed into the chart."` |
| ~5 s | `{from:30,to:40}` on a 32-bar chart | refused: `"The loop covers bars 30-40 but the chart for AUTUMN IN NEW YORK (rb1 page 40) has only 32 bars, so the take was not aligned to it."` |
| ~5 s | none, whole-page bar times | unchanged: `align="grid"`, `measures=32`, `harmonies=54`, `loop_from=null` |

**`test_app.py`** (run with `REALBOOK_HOME`/`OPENAI_API_KEY`/`OPENROUTER_API_KEY`
exported from the launch agent plist): **`ALL PASS`**, 0 FAIL, the coach tool
count unchanged at **52**. Eleven new loop checks pass, including the early-stop
alignment, the past-the-loop refusal, the out-of-range and inverted refusals, the
non-numeric refusal, the wrong-length bar times, and "with no loop the whole-tune
alignment is unchanged".

**`eval/solo_on_chart_adversarial.py`**: **`ADVERSARIAL PASS`** (exit 0), 37
checks, including a loop past the chart, an inverted loop, a non-numeric loop,
and six concurrent loop takes giving 6 distinct ids and 1 distinct result.

**Browser** (Playwright, live :8900, phone **402×874** and desktop **1280×800**):
with `Player.loopBars(9,16)` set on Autumn in New York (`rb1` p46 as shown, read
page 40), a recorded take returned
`{align:"grid", loop_from:9, loop_to:16, measures:8, grid_bars:32, harmonies:15}`
and the pane read **"Aligned to the chart: AUTUMN IN NEW YORK · rb1 p40 · bars
9-16 · 15 chords above the stave."** **`errs: []`** at both sizes (0 console
errors, 0 page errors; the only console line is the pre-existing
`apple-mobile-web-app-capable` deprecation warning).

**OpenSpec**: `openspec validate solo-loop-align --strict` is valid, and all
twelve changes validate under `--strict`.

## 5. What was NOT verified

- **No real horn recording.** Every take is synthesised (`eval/solo_test_signal.py`)
  or injected (a WebAudio oscillator for the browser pass). No real microphone and
  no real saxophone were used. The `#solo-status` line read `0 notes` in the
  browser pass precisely because the injected oscillator is not a horn.
- **Only one tune has a cached grid** (`rb1/40` = AUTUMN IN NEW YORK). Other tunes
  and pages were not measured against a real grid, and a first-time vision grid
  build inside a take was not timed.
- **The bar map in the browser pass was seeded** (a stored `maps` record and an
  uploaded 4 s recording), because `Player` only loads a map when the tune has a
  recording. The loop's bar times were therefore synthetic 2 s bars, not a real
  tap or a band track's computed map.
- **Not a load test.** Concurrency was 6-8 simultaneous takes over the in-process
  client.
- **macOS only.** Nothing was run on Windows or Linux; iOS is deliberately last.
- Carried over from `solo-on-chart` and still true: OSMD's own chord spelling is
  confirmed visually, not unit-tested; a chord falling inside a rest was not
  separately exercised; other instruments (B♭, F, bass clef) are verified at the
  API level, not rendered in the browser.

## 6. Running the checks yourself

```
cd /Users/jjohnson/Jazz && openspec validate solo-loop-align --strict
cd /Users/jjohnson/Jazz/RealBook-App
export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:REALBOOK_HOME" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
/opt/homebrew/bin/python3 test_app.py            # must print ALL PASS
REALBOOK_HOME=/Users/jjohnson/Jazz /opt/homebrew/bin/python3 eval/solo_on_chart_adversarial.py   # must print ADVERSARIAL PASS
```

The three exported values are live secrets: never print them, never copy one into
a file, a commit or a message.
