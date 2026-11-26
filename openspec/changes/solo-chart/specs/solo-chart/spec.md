# Spec Delta

## Purpose

Lets a player record a solo over a tune, have it transcribed to notes in the background, see it
notated beside the printed page, and practise it back — without disturbing any existing feature.

## ADDED Requirements

### Requirement: Recording a solo

The system SHALL let the player record the microphone into a take that can be transcribed, and SHALL
keep that recording so it can be played back. When the tune has a bar map, the system SHALL also let
the player capture only the A→B loop region.

#### Scenario: A free recording

- **WHEN** the player starts a solo recording and stops it
- **THEN** the system holds one recording of what was played and offers to transcribe it

#### Scenario: Capturing the loop region

- **WHEN** the player has set an A→B loop and chooses to record that region
- **THEN** the recording holds only the audio between the loop's start and end

### Requirement: The solo microphone is separate from the coach's

The system SHALL capture the solo through its own microphone stream and MUST NOT read or alter the
voice coach's gated microphone (`micTrack.enabled`) or its realtime session.

#### Scenario: Recording while the coach is idle

- **WHEN** the solo recorder opens the microphone
- **THEN** the coach's microphone gate is unchanged and the coach's realtime session is unaffected

### Requirement: Background transcription

The system SHALL transcribe a recording in a worker inside the server process and expose it through
`POST /api/solo/start` and `GET /api/solo/status/{id}` (with a route that returns the finished
result). A transcription MUST NOT block the player; the tune MUST remain playable and loopable while
a job runs.

#### Scenario: Starting a job

- **WHEN** a take is submitted to `POST /api/solo/start`
- **THEN** the system returns an id immediately and reports the job as queued, then running

#### Scenario: The player keeps working

- **WHEN** a transcription job is running
- **THEN** the player can still play, loop and slow down the tune without waiting for it

#### Scenario: The result is available

- **WHEN** the job reaches `done`
- **THEN** `GET /api/solo/status/{id}` reports it done and the result route returns the notes,
  the notation and the recording

### Requirement: The note model and its licence

The system SHALL transcribe monophonic pitch to notes with a single model whose licence is
permissive (MIT, Apache-2.0 or BSD) and whose files are small enough to ship inside the packaged
sidecar. The licence and size MUST be stated with the result. The system MUST NOT fall back to a
second model or a remote service.

#### Scenario: A monophonic line is transcribed

- **WHEN** a single-note take is submitted
- **THEN** the system returns one note per played note, each with its start, end and pitch

#### Scenario: The model's provenance travels with the result

- **WHEN** a result is returned
- **THEN** it names the model and its licence, and that licence is a permissive one

#### Scenario: A model that cannot be verified is refused

- **WHEN** no shippable, permissively-licensed model can be established
- **THEN** the system reports that plainly instead of guessing at an alternative

### Requirement: Quantisation versus free time

The system SHALL offer an "in time" quantisation that snaps the line to the tune's bar/beat grid when
one exists, and a "free time" mode that keeps the played rhythm and does not force it onto the bars.
The chosen mode MUST be recorded with the result and shown to the player.

#### Scenario: In time against the bar map

- **WHEN** a take is transcribed "in time" while a bar map exists
- **THEN** each note is placed on the beat grid the map describes and its bar and beat are reported

#### Scenario: Free time

- **WHEN** a take is transcribed "free time"
- **THEN** the notes keep the rhythm that was played and the result is marked as free time

### Requirement: Notating the solo

The system SHALL write the transcribed line as MusicXML and render it with the vendored
opensheetmusicdisplay, showing it as "Your solo — <tune>" beside the scanned page. The notation MUST
be monophonic and MUST tie notes that cross a barline rather than splitting them silently.

#### Scenario: The solo is shown on a page

- **WHEN** a result is opened for a tune
- **THEN** the sheet shows "Your solo — <tune>" beside the printed chart, rendered from the MusicXML

#### Scenario: A held note across a barline

- **WHEN** a note sustains across a barline
- **THEN** the notation ties the two noteheads instead of showing them as two separate notes

### Requirement: Practising the solo

The system SHALL play the recorded solo back through the existing `Player`, so it gets the A→B loop,
the pitch-preserving slow-down and the transpose behaviour without a second transport.

#### Scenario: Playing the take at half speed

- **WHEN** the player slows the solo to half speed
- **THEN** it plays back through the existing player without the pitch changing

#### Scenario: Looping the take

- **WHEN** the player sets an A→B loop on the solo
- **THEN** the loop repeats the chosen region through the existing player's loop
