# Proposal

## Why

The `solo-on-chart` change lays a recorded take out on the tune's own bar grid,
but only when the take covers the **whole** chart. A take recorded over a
**loop region** — the way a player actually woodsheds the bridge — is handled
wrongly, and this was measured in the code the app ships today:

- `static/index.html` cuts the take audio to the loop region (`takeAsWav`,
  line 5762) and then sends the metadata `bars: <the whole page's bar times>`
  and `loop: {a, b}` in **seconds** (lines 5800-5801).
- `server.py`'s `_solo_align` compares `take_bars = len(bars)` (the whole page's
  bar count) with the chart's bar count, and snaps the notes to those
  **absolute** bar times (lines 2492-2508).

So an eight-bar loop take of a 32-bar chart is either **refused** as a bar-count
mismatch or, when the two counts happen to agree, **silently laid out on the
tune's first bars** with the first bars' chords printed above it — the wrong
bars, and nothing says so. Two further consequences of the same root cause: the
take's length is read from the notes it happens to contain, so a take that ends
in trailing silence reads short and is refused; and the loop's start bar is
never honoured because the loop is only ever a pair of seconds.

## What Changes

- The page sends the loop as **chart bar numbers** (`loop: {from: <1-based bar>,
  to: <1-based bar>}`) alongside the loop's own bar times rebased to the take's
  start, so the server knows which bars of the chart the take covers.
- `_solo_align` places such a take on **exactly those bars**: the notes are
  snapped to the loop's own bar times, the written measures are the looped bars,
  and the changes printed above the stave are **those bars'** changes.
- The **declared loop span is the length authority**. A take that stops early
  with trailing silence is no longer refused; only a take that genuinely runs
  **past** the loop's last bar is refused, in one plain sentence.
- The pane names the bars it aligned to ("bars 9-16 of AUTUMN IN NEW YORK")
  instead of only the tune.
- A loop that is not inside the chart's own bars, or that has no grid at all, is
  refused plainly with the existing reasons.

## Capabilities

### New Capabilities

- `solo-loop-align`: a take recorded over a loop region is notated on the chart
  bars that loop covers, with those bars' changes, and the loop's declared span
  is the take's length.

### Modified Capabilities

None. `openspec/specs/` is empty and this project's changes are not archived, so
this is stated as a new capability rather than a delta on `solo-on-chart`.

## Impact

- `RealBook-App/server.py` — `_solo_align` and the solo record's metadata
  handling; new response keys naming the looped bars.
- `RealBook-App/static/index.html` — the solo record path (`finishRec`) sends the
  loop's chart bars and its rebased bar times; the "Your solo" pane names the
  bars.
- `RealBook-App/test_app.py` and `RealBook-App/eval/solo_on_chart_adversarial.py`
  — cover the looped take, the trailing-silence take and the out-of-range loop.
- No dependency added. No new licence. The whole-tune path and the free-time
  path are unchanged.
