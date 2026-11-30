# Proposal

## Why

The player asked for the bottom of the app to stop sitting on the music:

> "also clean up the bottom UI. so it never cuts off the pdf sheet music and
> everything is overlay instead of taking up space and overlapping each other
> like the record button and links underneath currently overlap. fix that
> please"

The strip was made to float, and the dock was stacked above the strip - but the
dock still lay over the chart. Measured on the installed build with BLUE BOSSA
open at 1440x900: the page picture ended at y=816 while the dock's content began
at y=751, so **75 px of the music was covered**, and the body had only 27 px of
scroll room, so no amount of scrolling got clear of it.

The cause is that the picture's height was a guess in a stylesheet
(`max-height: calc(100dvh - 232px)` for a dock assumed to be 132 px). The real
dock is 259 px tall and changes height as it talks, records and shows links, so
any number written down in CSS is wrong as soon as the dock changes.

## What Changes

- The free room is **measured at draw time**: from the top of the chart body to
  the first line that is not the music - the dock's content top (its box top
  plus its top padding), or the listen strip when that is higher.
- The page picture is capped to that room through an inline `max-height`, and
  the body's bottom padding is set to whatever is left below it, so the picture
  can always be scrolled clear.
- The fit re-runs whenever it could have changed: every picture load, every
  window resize, the chart opening or closing, and any change inside the dock
  (recording, the heard line, links appearing or leaving).
- A zoomed chart is left alone - the player asked to see it big.

## Capabilities

### New Capabilities

- `music-never-covered`: the sheet music is sized against the room the floating
  controls leave, measured at the moment it draws.

### Modified Capabilities

None.

## Impact

- Modified: `RealBook-App/static/index.html` (the fit module and its triggers),
  `RealBook-App/test_app.py`.
- Added: `openspec/changes/music-never-covered/**`.
- Dependencies: none. It only reads the layout the app already produces.
