# Proposal

## Why

The coach can talk, and it can grade a finished take, but it cannot hear the
player while they play. Today the microphone is push-to-talk: the voice session
is muted during a drill and the drill itself stops the coach entirely
(`setPracticeCapture(true)` sets `locked = false` and clears the buffer). So the
one thing a jazz teacher does — listen to a phrase, then say the one thing that
helps — is the one thing this app cannot do.

The player also has to fight the surface. The Coach page asks for a level and a
practice step through two `<select>` menus and a free-text input, and the
floating dock sits on top of the bottom of the card list, covering the "Practice
shelf" row in the user's screenshot. And the "glass" throughout is a flat
gradient with `--blur: none`, so it does not read as the iOS 26 material the
player asked for.

## What Changes

- **One microphone.** `window.Mic` is the single owner of `getUserMedia`, with
  music constraints (no echo cancellation, no noise suppression, no auto gain),
  reference-counted holds and an idle grace period. The voice coach, the tuner
  and the drill all take the same stream instead of opening the device three
  times.
- **A continuous ear.** `window.Ear` runs a pitch loop on that stream, segments
  notes with hysteresis, and emits a **phrase** when the player stops for ~450 ms.
  It reports what is sounding right now and whether a phrase is in progress.
- **Playing and talking share one session.** A finished phrase is sent into the
  live Realtime session as a compact `HEARD` text item — note names in the
  player's written key, durations, and the target comparison when a drill is
  running. The coach answers that, not a transcription of the horn.
- **Half duplex, so nothing is heard twice.** While a phrase is sounding, and
  while the coach is speaking, the outgoing track is disabled. The coach never
  hears the horn as speech and never hears itself.
- **A drill no longer silences the coach.** `setPracticeCapture` gates the
  microphone instead of ending the session, so the player can play a drill and
  ask about a bar in the same breath.
- **The dock is one row that does not cover the page.** Listen is the single
  primary control; record appears only while practising; the page reserves the
  room the dock actually takes.
- **No dropdowns on the Coach card.** Level and practice step are chips built
  from the curriculum, and the horn is already chosen in the header.
- **iOS 26 material.** Real translucency with `backdrop-filter`, hairline
  borders, specular highlights, concentric radii, and a spring press on every
  tappable surface.

## Capabilities

### New Capabilities

- `live-ear`: hearing the player while they play, answering a finished phrase,
  and living in the same session as the voice coach.

### Modified Capabilities

None. The existing drill, tuner and take pipelines keep their behaviour; they
change only where they get their microphone.

## Impact

- Modified: `RealBook-App/static/index.html` (mic owner, ear, phrase feed,
  dock, coach card, material), `RealBook-App/server.py` (`COACH_INSTRUCTIONS`
  playing-feedback block), `RealBook-App/test_app.py` (guards),
  `src-tauri/tauri.conf.json`, `RealBook-App/server.py` (`APP_VERSION`).
- Added: `openspec/changes/live-ear/**`.
- Dependencies: none. `pitchy` is already vendored and used by the tuner.
