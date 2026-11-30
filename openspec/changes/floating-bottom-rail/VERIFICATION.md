# Verification

## What was measured

| Before | After |
| --- | --- |
| The listen strip was a flex row in the sheet, about 130 px tall, and every pixel came out of the chart | `#sh-links` is `position: absolute; bottom: 0`, one row, 51 px, translucent and blurred |
| The dock's bottom edge and the strip's top edge were the same line, so `● Record` printed on "YouTube — play along" | The dock lifts by 88 px whenever `body.rails`: the lowest control ends 51 px above the strip |
| The player bar, when shown, shortened the page | `.ply` is an absolute overlay, `bottom: 51px` above the rail (measured 915-949 against a strip at 949-1000) |
| `.sheet .body` padding-bottom 152 px | 210 px, so the last system scrolls above the dock and the strip |

Measured at 1440x900 with BLUE BOSSA open: strip 51 px with 6 links, panes 933 px,
body scrollHeight 960 against clientHeight 933. At 402x874: strip 920-971, dock
controls ending 17 px above it, body scrollHeight equal to clientHeight (nothing
hidden).

## What was NOT proved

- The player bar was displayed by setting its `display` in the page, not by
  starting real audio. The geometry is what was proved; it does not prove the
  audio path.
- Real Safari and a real phone were not used; the widths were emulated in the
  browser that drives these checks.
- The packaged bundle at the time of writing; the numbers above are from the
  source tree, and the release was verified afterwards.
