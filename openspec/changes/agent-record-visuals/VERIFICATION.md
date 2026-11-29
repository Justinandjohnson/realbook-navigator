# Verification report — change `agent-record-visuals`

## 1. Platform

macOS on Apple silicon, `/opt/homebrew/bin/python3`, the live launch agent
`com.jjohnson.realbook` on port 8900 (restarted with
`launchctl kickstart -k gui/$(id -u)/com.jjohnson.realbook`).

## 2. What was proved

| Proof | Result |
|---|---|
| `python3 -m py_compile server.py audition.py test_app.py tools/catalog.py visual.py` | OK |
| `test_app.py` | **ALL PASS, 0 FAIL** (408 PASS lines) |
| Coach tool count (test + live `/api/coach/tools`) | **63**, with `record_take` and `show_visual` |
| `GET /api/visual?kind=chord&value=F%23-7` | 200, `image/svg+xml`, 4884 bytes, 25 rects + `<ellipse>` |
| Same input twice | byte-identical |
| `GET /api/visual?kind=chord&value=F%23-7&instrument=Eb` (live) | 200, `image/svg+xml`, **4949 bytes**, `<svg` |
| `GET /api/visual?kind=scale&value=Bb+major` | 200, `middle C` present |
| Bad kind → 400 | "unknown kind 'blob' - it draws chord, scale, interval" |
| Unreadable value → 400 | "'Zz' is not a scale I can draw - give a root and a mode, like 'Bb major'." |
| `openspec validate agent-record-visuals --strict` | valid |
| Every other change `openspec validate <name> --strict` | all 21 valid |
| Inline page scripts parse (`node --check` on all 3 blocks) | OK |

## 3. The tool count: 63, not 64

`tools/catalog.py` held **61** tools at HEAD (`git show HEAD:...` counted 61).
The two tools the brief names — `record_take` and `show_visual` — bring it to
**63**. The brief's Task 5 said "61 → 64" (a +3 delta) but named only those two
tools. No third tool was invented to reach 64.

## 4. What was NOT verified

- **No browser verification.** The Solo start/stop flow and the `show_visual`
  pane injection were exercised by parsing and by the route, not by driving a
  real page. The `MediaRecorder` path needs a real microphone, which this
  environment does not have.
- **No live call to `gpt-audio`.** `audition.py`'s new prompt, `_SHAPE` and
  `_measured` were exercised directly with synthesised note rows; a real
  judgment was not made (it needs the OpenAI key and a real take).
- The SVG is drawn deterministically; its **visual quality** was checked by
  rendering one chord to PNG with `rsvg-convert`, not by eye in the app.
