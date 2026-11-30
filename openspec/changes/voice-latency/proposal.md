# Proposal

## Why

The voice coach answered too late to feel like a conversation. The player
finished a sentence, silence, then a reply a second and a half or two later.
Measured against the running app, the delay was not the model thinking: it was
speech-to-text sitting in front of every turn, plus a detector that waited longer
than it needed to before it agreed the player had stopped.

## What Changes

- The reply no longer waits for the transcript. A turn is answered the instant
  the audio buffer is committed - the realtime model hears the audio itself, so
  it never needed the words. The transcript still arrives and still fills the
  dock's "I heard" line, and it can no longer trigger a second reply to the same
  words.
- Speech-to-text moves from `whisper-1` to `gpt-4o-mini-transcribe`: it was
  measured 594 ms faster on the same 4 s phrase, and it caught the whole
  sentence where `whisper-1` dropped the opening words.
- The detector's pre-roll padding drops 300 ms to 200 ms. Its silence window
  stays at 400 ms, because 300 ms split a sentence at its first comma.
- A remark made while the coach is still speaking is answered as soon as the
  interrupted reply finishes, rather than racing a second reply against it.

## Capabilities

### New Capabilities

- `voice-latency`: a spoken turn is answered from the audio at the moment the
  turn ends, with the transcript arriving afterwards as a label rather than as
  a gate.

### Modified Capabilities

None.

## Impact

- Modified: `RealBook-App/server.py` (the one session configuration, now built by
  `_realtime_session_body` so the suite can read it), `RealBook-App/static/index.html`
  (the voice event handling), `RealBook-App/test_app.py`.
- Added: `openspec/changes/voice-latency/**`.
- Dependencies: none. Nothing else in the app changes; drills, takes and the ear
  are untouched.
