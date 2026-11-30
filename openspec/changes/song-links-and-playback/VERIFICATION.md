# Verification

## What was proved, and how

Everything below was measured against the app running from the source tree on
`:8900` (the packaged bundle on `:8910` serves the previous release until it is
reinstalled), at 1440x900 unless a phone size is named.

### The links are always there

| Case | Result |
|---|---|
| A tune (BLUE BOSSA) | `#sh-links` → `LISTEN — BLUE BOSSA`, 6 links, first is `YouTube — listen` (primary) |
| A practice-book page (Klosé, *25 Daily Exercises*, page 12) | `LISTEN — 25 DAILY EXERCISES FOR SAXOPHONE`, 3 links: this page / this book / Spotify |
| Side pane open (`.sheet.split`) | strip still `display: block`, 188 px, 6 links — the rule that used to hide it is gone |
| Phone 402x874 | strip `display: block`, 255 px |

Before this change a practice-book page had **no strip at all**: `renderExLinks`
wiped `#sh-links` whenever the open page was a book page, and the CSS hid the
strip whenever any side pane was open.

### The coach brings the link up

| Action | Result |
|---|---|
| `get_tracks {title:'Autumn Leaves'}` with no sheet open | `shown: 'the coach tab'`, `#coach-links` with 6 anchors, note *"they are on screen now (the coach tab); the player can click the first one"* |
| the same, then `COACH.view='hub'; renderCoach()` | still 6 links — the strip is repainted by `Links.paint` from `mountAgentVisual` |
| `play_example {}` with AUTUMN LEAVES on the stand | `shown: 'the strip under the chart'`, note *"the listen link is on screen …"*, strip reads `LISTEN — AUTUMN LEAVES` |

Two defects were caught only because this was driven in the real page:

1. `showPage` passed the bare `links` array to `Links.show`, which reads
   `payload.links` — every tune's strip came out empty.
2. `Links.onCoachTab` inserted `#coach-links` and then called `switchTab('coach')`,
   which re-renders the coach tab wholesale and deleted it. The coach would have
   said "they are on screen" with nothing on screen.

### A picture can be heard

| Case | Result |
|---|---|
| `show_visual {kind:'arpeggio', value:'C^7'}` (E♭ profile) | `.vplay` reading `▶ Hear it` inside `#sh-visual`; pressing it → `▶ Play again` |
| the coach-tab copy of the same picture | same button, driven by `AGENT_SOUND` |
| `Read the notes on this page` on a readable page | `#ex-hear` reading `▶ Hear the first 4 bars · played from the notes on this page`; pressing it → `▶ Play it again` |
| an unreadable page | no `#ex-hear` row is built |

`/api/visual?fmt=json` for that arpeggio in E♭ returns exactly
`A4 C#5 E5 G#5` with MIDI values, and the same `svg` the image route returns —
because `notes_for()` and `svg()` now share `_build()`.

### Automated

`test_app.py`: **ALL PASS**, 0 failures, 63 coach tools. Nine guards added:
a tune's first link is a listen link; every link has a label and an http
address; a book page has its own page link; the JSON notes equal the drawn notes
and the SVG is present; every note has a MIDI pitch; the page contains
`window.Links` and the coach-tab host; the page contains `window.Notation`,
`AGENT_SOUND`, `ex-hear` and `vplay`; `$('#sh-links').innerHTML = ''` is gone;
`Links.show` is called from the coach's own link actions and `show_visual` asks
for `fmt=json`.

## What was NOT proved

- **That the sound was audible.** The evidence is the control's state change
  (`▶ Hear it` → `▶ Play again`), which proves `Notation.play` ran and
  `Drill.hear` accepted the notes. The speakers were not listened to, and the
  browser was driven headless, so nothing confirms the pitch or the tone that
  came out. `Drill.hear` is the same Web Audio path the drill's own **Hear it**
  button has used since v0.9, which is the reason for trusting it here.
- **That the YouTube results are the right recordings.** The links are searches,
  not pinned videos, so their quality depends on YouTube. What is proved is that
  they open and carry a query naming the tune or the book and page.
- **That every page of every book can be read for playback.** One readable page
  (scales, `The Complete Saxophone Scales Collection` p7) and one unreadable page
  (`Joe Allard Pedagogy` p15) were exercised; the honest "no music the machine can
  read" path was exercised on the second.
- **The packaged bundle.** `:8910` still serves 0.10.18; the release that installs
  this has not been run at the time of writing.
- **A real microphone, a real click on a real YouTube link, and the phone's own
  Safari.** All proof is Chromium at the two sizes above.
