# Proposal

## Why

The player asked for the practice to come out of the books on the shelf, in the
main view beside the tune — and for the app to stop inventing drills:

> "i don't want random drill in a side panel. i want it to bring up everythng int
> he main view side by side with the songs so ican see it well and it should tell
> me what i'm playing to practice from the books we have that have specific stuff
> or us to do. i don't want othe ai to alsomake stuff up for the right side panel
> as drills. the drills are the books. and the ai wants the panel to do is should
> a visual of what shappening"

Today three things work against that. A drill arrives as a floating 440 px card
in the corner, so the exercise is the smallest thing on screen and the chart is
hidden behind it. The reference panel injects a generated key drill of its own
(`autoKeyDrill`), which is exactly the invented material the player rejected.
And the plan the app offers is chosen from a topic string, not from the tune
actually open, so it cannot say "this is what you are playing, here is what to
practise".

The shelf already holds the answer: 107 practice books, 1954 indexed sections
with real labels ("Long tones — warm-up and tone production", "F major modes —
Ionian to Locrian + diatonic arpeggios", "The blues scale and its use"). None of
that needs a model to think of anything.

## What Changes

- A **practice pane in the main view**, beside the chart: the tune on the left,
  the book page on the right, both readable at once. Nothing floats over them.
- The pane opens on **what the player is playing** — the tune, its written key
  and the chord qualities it actually uses, read from the machine-read changes —
  and then lists real **book pages to practise**, each naming its book and page
  and stating why it was picked.
- Every pick is deterministic and comes from the shelf index: a tone page, a
  page in the tune's own key, a page drilling the qualities the changes contain,
  and a blues or minor page when the form calls for one. Same tune, same list,
  every time. No model chooses, and no notes are generated.
- A chosen page **opens in the pane at reading size** and can be drilled from
  itself: its bars are read, sounded and graded against the page.
- The reference panel stops injecting drills. It holds the changes and whatever
  picture the coach draws, and nothing else.
- The coach's `run_drill` is described as a last resort that must name a shelf
  page, so the model is steered to the books rather than to invented notes.

## Capabilities

### New Capabilities

- `practice-from-books`: the practice surface is the shelf, shown beside the
  tune and chosen from the tune's own key and changes.

### Modified Capabilities

- `coach-visuals`: the reference panel is for the picture only.

## Impact

- Modified: `RealBook-App/server.py` (shelf section index, the plan endpoint),
  `RealBook-App/static/index.html` (the practice pane, the drill panel mounting
  inside it, the removal of `autoKeyDrill`), `RealBook-App/tools/catalog.py`
  (the wording that steers the coach to shelf pages), `RealBook-App/test_app.py`.
- Added: `openspec/changes/practice-from-books/**`.
- Dependencies: none new. It reuses `/api/notation`, `/api/exercise/chart`,
  `/api/changes` and the existing drill engine.
