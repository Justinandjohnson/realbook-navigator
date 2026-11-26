# Spec Delta

## Purpose

Give the app a way to hear one instrument out of a mixed recording — separate it
by our own ONNX inference, clean it up, and hand it to the transcriber that
already turns a take into notation and MIDI the player can edit — without
shipping any non-permissive weight or a PyTorch runtime.

## ADDED Requirements

### Requirement: An instrument is isolated by our own ONNX inference

The system SHALL separate a recording into stems with an ONNX graph run through
`onnxruntime` and numpy only. It MUST NOT require PyTorch, TensorFlow,
torchaudio, or any third-party source-separation package at runtime, and it MUST
NOT use or download a model weight that is not permissively licensed.

#### Scenario: A recording separates into named stems
- **WHEN** a mixed recording is submitted for isolation
- **THEN** the system produces named stems (drums, bass, other, vocals, guitar,
  piano) as audio the app can fetch

#### Scenario: No non-permissive weight or runtime ships
- **WHEN** the shipped application and its bundle are inspected
- **THEN** the isolation model is the MIT HT-Demucs export and no PyTorch or
  other non-permissive component is present

### Requirement: The isolated part is enhanced before it is used

The system SHALL enhance an isolated stem — at least a high-pass, a noise
suppression and a loudness normalisation — and MAY keep only the harmonic content
of a detected line. An enhancement that cannot improve a stem SHALL say so rather
than pretend, and enhancement MUST NOT invent signal that was not in the
recording.

#### Scenario: A stem is cleaned up
- **WHEN** a stem is isolated and enhancement is chosen
- **THEN** the returned audio is denoised, high-passed and normalised, and the
  result reports which steps ran

#### Scenario: Enhancement that cannot help says so
- **WHEN** a stem is effectively silent or already clean
- **THEN** the result says the enhancement had nothing to remove rather than
  reporting a change it did not make

### Requirement: The cleaned take goes into the existing solo pipeline

The system SHALL hand a cleaned stem to the EXISTING solo transcriber so that
notation, the MusicXML render and the in-place editor are the ones that already
ship. It MUST NOT add a second transcriber or a second notation path.

#### Scenario: Transcribe a cleaned stem
- **WHEN** the player asks to transcribe an isolated, enhanced stem
- **THEN** the take is submitted to the existing solo route and the resulting
  notation appears in the existing solo pane and opens in the existing editor

#### Scenario: The app names the source
- **WHEN** a solo is transcribed from an isolated stem
- **THEN** the result names which stem and which enhancement it came from

### Requirement: The horn is named honestly

The system SHALL NOT claim a saxophone (or any lead-horn) stem. It SHALL say
which stem it took, and SHALL offer the choice of removing the band — the stems
other than the one that carries the line — as a named option.

#### Scenario: There is no horn stem
- **WHEN** the player asks to isolate "the horn"
- **THEN** the system explains that the horn is not its own stem and does the
  band-removal that leaves it, naming what it removed

### Requirement: A recording it cannot use is refused plainly

The system SHALL refuse, with one plain sentence and no traceback, a recording
that is empty, larger than the cap, not a readable audio file, or carries
unreadable metadata, and SHALL refuse an unknown stem name.

#### Scenario: Each bad input is refused
- **WHEN** an empty take, an oversize take, an unreadable take, unreadable
  metadata, or an unknown stem is submitted
- **THEN** each is refused in one plain sentence and no job is created

### Requirement: It runs beside the practice, in the existing process

The system SHALL run isolation as a background job inside the existing server
process with a job id and status polling, so the player is not blocked, and the
result SHALL name its own limits.

#### Scenario: The player is not blocked
- **WHEN** an isolation job is running
- **THEN** the app stays responsive and the player keeps working

#### Scenario: The result names its limits
- **WHEN** an isolation result is returned
- **THEN** it states that the horn is not its own stem and that separation
  quality varies with the recording
