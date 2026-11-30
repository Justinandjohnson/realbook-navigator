# Tasks

- [x] 1.1 Pass `openspec validate floating-bottom-rail --strict` before any implementation code
  - Evidence: `Change 'floating-bottom-rail' is valid`, with only these four files present.
- [x] 2.1 The listen strip floats along the bottom edge instead of taking a flex row
  - Evidence: `#sh-links` computes `position: absolute`, `bottom: 0`, height 51 px, at 1440x900 and at 402x874; the strip is still `display: flex` with 6 links while a side pane is open.
- [x] 2.2 The voice dock steps above the rail, so the record button is never on a link
  - Evidence: with BLUE BOSSA open the lowest dock control (the hint line) ends 51 px above the strip with no player, and 17 px above the player bar when it is showing; before the change the dock's bottom edge and the strip's top were the same line.
- [x] 2.3 The player bar is an overlay that stacks above the rail
  - Evidence: `.ply` is `position: absolute`, `bottom: 51px` when `body.rails`, and measured 915-949 with the strip at 949-1000 (gap 0 = flush, no overlap).
- [x] 2.4 The page of music is not shortened by the controls
  - Evidence: `.panes` measured 933 px tall with the strip showing (it was ~130 px shorter when the strip was in flow), and `.sheet .body` carries `padding-bottom: 210px` so the last system scrolls clear.
- [x] 3.1 Closing the chart takes the rail away
  - Evidence: `close()` calls `Links.clear()`, which empties the strip and removes `body.rails`.
- [x] 4.1 Proven in the browser at desktop and phone widths with no console errors
  - Evidence: 0 console errors at 1440x900 and at 402x874, with the practice pane open, with the side pane open, and with the player bar forced on.
- [x] 4.2 `test_app.py` ALL PASS at the expected coach tool count
  - Evidence: ALL PASS, 65 coach tools.
- [x] 5.1 `openspec validate floating-bottom-rail --strict` passes and `VERIFICATION.md` names what was not proved
  - Evidence: `VERIFICATION.md`.
