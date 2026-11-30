# Verification — explain like I'm fifteen

The player asked: **"okay make sure the agent can explain eli15 everything when asked"**.

## What the coach can do now

| Asked | What happens |
|---|---|
| "explain a ii-V-I" | Plain sentence, one comparison, one thing to try, and the app's own notes for the idea, on a card beside the chart |
| "what does that mean?" / "simpler" / "ELI15" | Same card; the instructions make plain words the default rather than a special case |
| Explain something with notes in it | Passes `chord` or `scale`; the card names the notes the app computed, in the player's own written key, and can sound them |
| Nothing open in the sheet | The card appears on the coach tab and stays there across redraws |

## Measured

- `GET /api/coach/tools` → **65** tools, `explain` present.
- With BLUE BOSSA open, `Coach.act('explain', {topic:'what a guide tone is', chord:'C^7'})` → `{ok:true, shown:'the chart pane', facts:'A4 C#5 E5 G#5'}`; `#sh-eli` was `#sh-side`'s first child; heading `In plain words · what a guide tone is`; `.eli-like` and `.eli-try` present; four `.eli-note` chips `A4 C#5 E5 G#5`.
- Pressing `▶ Hear it` → `▶ Play again`, a 4-notehead `.nota` staff inside the card, notes lighting one at a time.
- Sheet closed, `Coach.act('explain', {topic:'what a ii-V-I is', scale:'Bb major'})` → `shown:'the coach tab'`, card inside `#coach-visual`, 8 chips, `keptAfterRedraw: true` after `COACH.view='hub'; renderCoach()`.
- Console: **0 errors** at 1440x900 and at 402x874.
- `test_app.py`: **ALL PASS**, 65 coach tools.

## The instructions actually say it

`COACH_INSTRUCTIONS` gained `EXPLAINING IT SIMPLY (ELI15)`: assume no theory at all; use the `explain` tool so the words are on screen; one idea in one sentence; every term defined in six words or fewer the first time; one comparison then stop; one example from the page; spoken answer three sentences at most, ending by asking them to play it; never "does that make sense?" or "as you know".

The realtime payload had a hard budget of 52 000 characters and the new rules pushed it over, so the wording was tightened (and the `explain` action's schema descriptions shortened) until instructions + tools measured exactly **52 000**. No budget was raised to make the suite pass.

## What was NOT proved

- **That the voice model obeys the new rules in speech.** Driving a real spoken turn needs a microphone; only the instruction text and the card path were exercised. The card is the guarantee — it holds the words whatever the voice does.
- **Audible playback.** Pressing the button changed its label and drew the staff; the browser was driven without audio output, so "sound came out of the speakers" is not proved here.
- **The quality of a model-written explanation.** The proofs above feed fixed sentences, which is deliberate: the app's job is to show what it is given alongside facts it computed. Whether a given explanation is *good* is a judgement for the player.
- **Every topic.** One chord-based card, one scale-based card, one no-notes card.
