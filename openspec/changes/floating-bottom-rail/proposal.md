# Proposal

## Why

The player said, with a screenshot of BLUE BOSSA in the packaged app:

> "also clean up the bottom UI. so it never cuts off the pdf sheet music and
> everything is overlay instead of taking up space and overlapping each other
> like the record button and links underneath currently overlap. fix that please"

Three separate faults were visible. The listen strip was a flex row, so its
~130 px came straight out of the page of music. The voice dock (start listening,
record, read me this page, and its hint line) sat at the bottom edge of the
screen while the strip sat just above it, so the record button landed on top of
"YouTube — play along". And the player bar, when it appeared, shortened the page
again.

## What Changes

- The listen strip becomes a **floating rail along the bottom edge**: one row,
  sideways when there are many links, translucent and blurred, so a hair of the
  page shows through it. It takes no height from the chart.
- The **voice dock steps up above that rail** whenever links are showing, so the
  one red button is never on top of a link.
- The **player bar is an overlay too**, and it sits directly above the rail, so
  the three bottom bars stack instead of covering each other.
- The chart's own bottom padding grows to clear the rail and the dock, so the
  last system can always be scrolled out from under them.

## Capabilities

### New Capabilities

- `floating-bottom-rail`: the bottom controls never take height from the page
  of music and never overlap each other.

### Modified Capabilities

None.

## Impact

- Modified: `RealBook-App/static/index.html` (the `#sh-links` rail, `body.rails`,
  `.vdock` lift, `.ply` overlay, the chart body's bottom padding, `Links.clear`
  and the sheet's close path), `RealBook-App/test_app.py`.
- Added: `openspec/changes/floating-bottom-rail/**`.
- No server change, no new coach tool, no prompt-budget cost.
