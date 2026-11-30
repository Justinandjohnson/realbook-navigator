# Proposal

## Why

Two things the player asked for after using the app:

1. "we want it to always include the link for the song for every song but also
   the agent should be able to bring it up for you to click on." A tune does
   have links, but they live in a strip that disappears the moment the reference
   pane opens, and a practice-book page has none at all. Worse, the coach is
   told to "put these on screen" when it fetches them and has no way to do it -
   so it says "check out the YouTube link" and the player sees nothing.
2. "it should be able to play the midi of any notation it gives me to try
   currently it doesn't." The drill has a Hear it button, but a picture the
   coach draws, and the notes read off a page, are silent.

## What Changes

- One link strip, always on screen under the music, for a tune **and** for a
  practice-book page. Every tune's first link is a listen link, so there is
  never a song with no link.
- The coach's `get_tracks` and `play_example` **render** what they return: the
  links become clickable buttons in the sheet, or in the Coach tab when no page
  is open. What the coach says it has shown is what is on screen.
- Every drawn picture and every read page gets a **Hear it** control that plays
  the notes, in the player's sounding pitch, through the same synth the drills
  already use. The note list comes from the drawing code itself, so the sound
  and the picture cannot disagree.
- A page the machine cannot read stays silent and says why, rather than playing
  something invented.

## Capabilities

### New Capabilities

- `song-links`: a link for every tune on screen, and a coach that can put one
  there.
- `notation-playback`: any notation the app shows can be heard.

### Modified Capabilities

None.

## Impact

- Modified: `RealBook-App/visual.py` (note list beside the drawing),
  `RealBook-App/server.py` (`/api/visual` as JSON, `/api/tracks` for a book
  page), `RealBook-App/static/index.html` (link strip, coach handlers,
  playback), `RealBook-App/tools/catalog.py` (the two link actions say they
  display), `RealBook-App/test_app.py`.
- Added: `openspec/changes/song-links-and-playback/**`.
- Dependencies: none. Playback reuses the drill's existing Web Audio synth and
  the sheet's existing link strip.
