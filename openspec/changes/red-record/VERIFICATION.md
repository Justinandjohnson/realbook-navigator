# Verification report — change `red-record`

## Platform

macOS on Apple silicon, the live launch agent on :8900, Chromium driven by
Playwright with its fake microphone.

## What was built

One red `● Record` button in the voice dock. The take it makes knows the song
because the app does: the practice context (tune, book, page, key) is captured
when a chart opens and kept after the sheet closes, mirrored to
`localStorage['rb.practice']`. On stop the take is transcribed and sent to the
existing ear, and the dock says what it was judged against.

## What was proved

| Proof | Result |
|---|---|
| `openspec validate red-record --strict` before code | valid |
| The button exists and is red | `#vrec`, `linear-gradient(150deg, rgb(224,72,60)…)`, `● Record` |
| One press records | label `■ Stop`, `TakeRec.recording true`, dock note `Recording BLUE BOSSA - press Stop when you finish.` |
| The take knows the tune | stored take: `tune BLUE BOSSA · book rb1 · page 56 · state done · notes 12` |
| Second press stops and transcribes | Solo pane opened, 12 notes |
| The ear route reached | `POST /api/audition/judge {id}` returned 503 with a plain sentence |
| `test_app.py` | `ALL PASS`, 0 failures, 63 coach tools |

## The blocker found, which is not a code defect

**The OpenAI account has no credits.** The provider answered
`429 insufficient_quota: "You have no credits remaining."` to the ear. The app
now says that plainly instead of echoing provider JSON:

> the ear cannot listen because the OpenAI account has run out of credits - add
> credits at https://platform.openai.com/settings/organization/billing/ and it
> will work again. Nothing else in the app needs it.

This also explains the `429` console entries seen earlier on the reader page and
means the **voice coach cannot answer at all** until credits are added - the
Realtime session and the ear use the same key.

## What was NOT verified

- **A successful judgment was not rendered** from this button, because the judge
  could not run for lack of credits. The rendering path (`Solo.showVerdict`) is
  the one proved in v0.9.0 and is unchanged.
- **No real saxophone** was recorded. The microphone path was exercised with
  Playwright's fake input.
- **The looped bars are not yet passed** to the judge; the take carries the bar
  map but the loop span is only computed in the drill path.
- Not through the installer in this run unless the release step below ran.
