# Verification

## The defect, measured before the fix

Installed build 0.10.24, 1440x900, BLUE BOSSA open:

| Part | Top | Bottom |
|---|---|---|
| Page picture | 48 | **816** |
| Dock box | 741 | 1000 |
| Dock content (box + 10 px padding) | **751** | 898 |
| Listen strip | 949 | 1000 |

Music covered by the dock: **75 px**. Chart body scroll room below the picture:
27 px. The stylesheet capped the picture at `calc(100dvh - 232px)` = 668 px for a
dock assumed to be 132 px, but the picture measured 768 px and the dock 259 px.

## After the fix

| State | Clearance between music and dock content | Picture |
|---|---|---|
| 1440x900, practice pane open | 8 px | 672 px |
| 1440x900, practice pane closed | 8 px | 672 px |
| 1440x900, player bar shown | 8 px | 672 px |
| 402x874 phone | 34 px | 604 px |

`overlapOfMusic` measured **0** at 1440x900 with BLUE BOSSA open, `FitMusic`
present, inline `max-height: 672px`, body padding set from the measured floor.
0 console errors in every state.

## Suite

`test_app.py` ALL PASS, 65 coach tools, including five new checks covering the
measurement, the dock-content floor, the strip floor, the re-fit triggers and
the zoomed chart.

## What was NOT proved

- Audible or visible behaviour on a real external monitor with unusual scaling;
  the measurement is in CSS pixels from one display.
- A chart so short that the room cap never binds - the cap is a maximum, so this
  is expected to be a no-op, but it was not exercised separately.
- The player bar was shown by setting `display` rather than by starting real
  audio, so its height is the real bar but it was not playing.
- Real Safari and a real phone; the browser used was Chromium at the two widths
  above.
