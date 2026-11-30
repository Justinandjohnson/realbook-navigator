# voice-latency

## ADDED Requirements

### Requirement: A spoken turn is answered without waiting for its transcript

When the microphone is listening and the player stops speaking, the app SHALL
ask the coach for a reply as soon as the audio buffer is committed, without
waiting for the speech-to-text transcript. The transcript SHALL still be shown
as what the coach heard, and a turn already answered this way SHALL NOT be
answered a second time when its transcript arrives.

#### Scenario: a plain question in the dock
- **WHEN** the player taps listening, says a sentence and stops
- **THEN** the coach starts replying from the committed audio, and the dock's "I
  heard" line fills in when the transcript arrives, without a second reply

#### Scenario: a noise that is not a turn
- **WHEN** the player makes a short sound under 600 ms
- **THEN** it is not answered, and a short unaddressed noise still goes through
  the existing turn gate

### Requirement: The voice session is configured for the shortest turn

The session SHALL transcribe with `gpt-4o-mini-transcribe` in English, keep the
detector's prefix padding at 200 ms and its silence window at 400 ms, and leave
`create_response` false so the page - not the server - decides when to reply.

#### Scenario: the configuration is read by the test suite
- **WHEN** the suite builds the session body
- **THEN** it sees the fast transcription model, 200 ms padding, a 400 ms silence
  window and `create_response` false

### Requirement: Talking over the coach is answered after, not on top

A turn committed while the coach is still speaking SHALL be answered when the
interrupted reply finishes, so the player is never left with no answer and never
answered twice at once.

#### Scenario: the player interrupts
- **WHEN** the player speaks while a reply is playing
- **THEN** the reply stops and the new turn is answered as soon as that reply is done
