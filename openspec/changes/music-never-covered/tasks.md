# Tasks

- [x] 1.1 Pass `openspec validate music-never-covered --strict` before implementation code
  - Evidence: `Change 'music-never-covered' is valid`.
- [x] 2.1 Measure the free room at draw time and cap the picture to it
  - Evidence: `window.FitMusic` in `static/index.html` reads the chart body's top and the first non-music line, then sets an inline `img.style.maxHeight`.
- [x] 2.2 Take the floor from the dock's content top and the listen strip
  - Evidence: `vd.getBoundingClientRect().top + getComputedStyle(vd).paddingTop`, and `Math.min` with `strip.getBoundingClientRect().top` when the strip is displayed.
- [x] 2.3 Set the body's bottom padding from the measured floor
  - Evidence: `body.style.paddingBottom = Math.max(8, Math.round(window.innerHeight - floor + 12)) + 'px'`.
- [x] 3.1 Re-fit on every change that can move the floor
  - Evidence: capture-phase `document.addEventListener('load', soon, true)` for every picture, `window.addEventListener('resize', soon)`, and MutationObservers on `#sheet` (class), `.vdock` (attributes, children, subtree) and `#sh-links`.
- [x] 3.2 Leave a zoomed chart alone
  - Evidence: `if (body.classList.contains('zoomed')) img.style.maxHeight = 'none';`.
- [x] 4.1 The music clears the dock in every state, measured
  - Evidence: 1440x900 BLUE BOSSA - practice pane open `clear 8 px`, pane closed `8 px`, player bar shown `8 px`, picture 672 px (was 768 with 75 px covered); 402x874 `clear 34 px`, picture 604 px.
- [x] 4.2 The suite guards it
  - Evidence: five new checks (`music: the picture is sized against the room actually free`, `... measured from the dock's content, not its box`, `... the listen strip also marks the floor`, `... every picture and every resize re-fits it`, `... a zoomed chart is left to be big`); `test_app.py` ALL PASS.
- [x] 5.1 Ship it and prove it on the installed app
  - Evidence: version 0.10.25 released, `release.sh` clean, installed `/Applications` 0.10.25, tag `v0.10.25`, and the packaged window measured at `overlapOfMusic 0`.
