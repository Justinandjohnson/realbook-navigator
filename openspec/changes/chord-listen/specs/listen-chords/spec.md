# Spec Delta

## Purpose

Let the app hear the chords in a recording and write them onto the tune, using a
recogniser that is the project's own code and ships under permissive terms only,
so chord recognition does not become the one part of the product that depends on
a licence the project cannot ship.

## ADDED Requirements

### Requirement: The chords are heard by our own recogniser

The system SHALL transcribe the chords of a recording with a recogniser written
in this repository that runs on `numpy` alone, and SHALL NOT ship or download any
model weight that is not permissively licensed, and SHALL NOT require PyTorch,
TensorFlow or any runtime the packaged application does not already carry.

#### Scenario: A take comes back as a chord chart
- **WHEN** a recording is posted to the chord route with the tune's identity
- **THEN** the system returns a chord for each bar it judged, an estimated key, and a MusicXML chord chart

#### Scenario: Nothing non-permissive ships
- **WHEN** the packaged sidecar is inspected for the recognise feature
- **THEN** it contains no PyTorch build, no external weight file, and no component whose licence is not MIT, Apache-2.0, BSD or equivalent

#### Scenario: The DSP front end is ours
- **WHEN** the spectrogram, the harmonic/percussive split, the chromagram and the template matching are reviewed
- **THEN** they are the repository's own code built on `numpy`, not a wrapper around a third-party chord package

### Requirement: The chords land on the tune's own bars

The system SHALL report each recognized chord against the tune's bar number, using
the songbook bar grid for that page when one can be read and its own bar count
when one cannot, and SHALL say in the result which of the two it used so a bar
number always means something the reader can find on the printed chart.

#### Scenario: A grid exists
- **WHEN** the recording's page has a bar grid
- **THEN** the result names the grid's book and page, its bar count, and which bars the chords are on

#### Scenario: No grid can be read
- **WHEN** the page has no bar grid
- **THEN** the chords are reported against the recogniser's own bars and the result says no chart grid was used

#### Scenario: The chords follow the changes the chart already shows
- **WHEN** the recognized chords are compared with the machine-read changes for the same page
- **THEN** they cover the same tune and are reported in the take's instrument by the same pitch move the changes view uses

### Requirement: A chord it cannot judge is left unclear

The system SHALL attach a confidence to every bar it reports and SHALL report a
bar whose chord it cannot judge as unclear rather than inventing a chord, so a
doubtful bar is visible as doubtful and never presented as heard.

#### Scenario: A low-confidence bar
- **WHEN** a bar's best template match falls below the reported confidence floor
- **THEN** that bar is reported unclear and no chord symbol is printed above it

#### Scenario: Silence
- **WHEN** a bar is silence or noise with no harmonic content
- **THEN** that bar is reported unclear rather than given a chord

### Requirement: The result is a chart the app already knows how to use

The system SHALL write the recognized chords as a MusicXML chord chart using the
repository's existing writer, SHALL render it with the notation engine the app
already vendors, and SHALL make the chart available to the in-place chart editor
so a wrong chord is corrected by hand instead of re-recorded.

#### Scenario: The chart renders
- **WHEN** the chord chart is opened in the app's chord pane
- **THEN** the recognized chords are drawn above the stave

#### Scenario: The editor can fix a chord
- **WHEN** the recognized chart is opened in the editor
- **THEN** its bars and chords are editable and an edit is exported like any other chart

#### Scenario: An unclear bar prints nothing
- **WHEN** a bar was reported unclear
- **THEN** the written chart carries no chord for that bar

### Requirement: A recording it cannot use is refused plainly

The system SHALL refuse a take it cannot analyze with one plain sentence naming
the reason, and SHALL NOT return a chord chart built from a take it could not
read; the refusals cover an empty take, a take larger than the cap, a take that
is not the required sample rate and channel count, and metadata it cannot parse.

#### Scenario: An empty take
- **WHEN** the posted body is empty or too short to be audio
- **THEN** the system refuses it and says the take was empty

#### Scenario: A take of the wrong shape
- **WHEN** the posted audio is not 22 050 Hz mono
- **THEN** the system refuses it and says the take must be 22 050 Hz mono

#### Scenario: Unreadable metadata
- **WHEN** the identity header cannot be parsed
- **THEN** the system refuses the request rather than guessing the tune

### Requirement: It runs beside the practice, in the existing process

The system SHALL run the recognition as a background job inside the existing
server process, returning a job identifier immediately and reporting progress by
status, so the player keeps practising while the chords are worked out, and it
SHALL be honest in the result about what it did not hear.

#### Scenario: The player is not blocked
- **WHEN** a long take is submitted
- **THEN** the request returns a job identifier at once and the app stays usable while the job runs

#### Scenario: The result names its limits
- **WHEN** a result is returned
- **THEN** it names the source it analyzed and carries a plain note about what a mix with drums and reverb means for the reading
