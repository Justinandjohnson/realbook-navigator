# Spec Delta

## Purpose

Three things the coach should be able to do but cannot: start a free recording
for the player, draw a chord or scale or interval as one deterministic picture
instead of describing it, and refuse to name pitches it never measured. A small
ease-of-use line keeps a brand-new player from stalling on the very first choice.

## ADDED Requirements

### Requirement: The agent can record a free take

The system SHALL let the agent start and stop a free recording of whatever the
player plays, using the same recorder the Solo pane already uses, and SHALL
return the finished, transcribed take.

#### Scenario: A take is recorded start to stop
- **WHEN** the agent starts a recording and then stops it
- **THEN** the take is recorded, transcribed, and returned with its id, note
  count and notes

#### Scenario: The pane keeps working
- **WHEN** the player uses the Solo pane's own Record button
- **THEN** it records and transcribes exactly as before, unchanged

#### Scenario: A second start, or no microphone, is refused plainly
- **WHEN** a recording is already running, or the microphone is refused
- **THEN** the start is refused with one plain sentence and nothing is recorded

### Requirement: A chord, scale or interval is drawn as one deterministic picture

The system SHALL draw a chord, a scale and an interval as a single SVG that
contains BOTH a piano keyboard (two octaves, middle C marked, the tones filled
with the root in the accent colour) AND a staff (five lines, a treble clef area,
note heads placed by a diatonic step calculation, accidentals shown as text),
labelling every note by name, and SHALL return identical bytes for identical
input.

#### Scenario: A chord draws a piano and a staff
- **WHEN** a chord symbol is requested
- **THEN** the SVG holds a piano keyboard with the chord tones filled and a staff
  with the note heads in their correct positions, each labelled

#### Scenario: A scale and an interval draw the same way
- **WHEN** a scale or an interval is requested
- **THEN** the same piano-plus-staff picture is drawn for its notes

#### Scenario: The same input gives the same bytes
- **WHEN** the same kind, value, instrument and mode are requested twice
- **THEN** the two SVGs are byte-identical

#### Scenario: An unreadable value is refused in a sentence
- **WHEN** the value is not a chord, a scale or an interval
- **THEN** the request is refused with 400 and one plain sentence

#### Scenario: A bad kind names the kinds it knows
- **WHEN** the kind is not one the generator draws
- **THEN** the request is refused with 400 naming `chord`, `scale` and `interval`

### Requirement: The drawn notes agree with the MIDI export

The system SHALL move the drawn notes into the player's written key with the same
theory table the MIDI export uses, so a picture and an exported part name the same
notes.

#### Scenario: A transposing instrument is drawn in its own key
- **WHEN** a chord is drawn for an E flat instrument
- **THEN** the notes are the written notes that instrument reads

### Requirement: The coach shows the picture, never only describes it

The coach SHALL call `show_visual` when it explains a chord, a scale or an
interval, so the player always sees a piano and a staff.

#### Scenario: Explaining a chord
- **WHEN** the coach explains a chord, scale or interval
- **THEN** it puts the picture on the reference panel and says it has

### Requirement: The ear never claims pitches

The system SHALL judge a take on time, tone, phrasing, articulation, dynamics and
how the line sits on the changes, SHALL report the note count and any audible
words, and SHALL NOT name pitches or invent notes; a range SHALL be reported only
when it is derived from notes the app already measured.

#### Scenario: The prompt forbids naming pitches
- **WHEN** a take is sent to be judged
- **THEN** the instruction says the notes are already measured and no pitches may
  be named

#### Scenario: The range is the measured range
- **WHEN** the app supplied the take's measured notes
- **THEN** `heard.range` is forced to their measured lowest to highest and
  `heard.measured` is their count

#### Scenario: No notes, no range
- **WHEN** no notes were supplied
- **THEN** `heard.range` is empty and no range is fabricated

#### Scenario: A non-JSON answer keeps its words
- **WHEN** the ear answers in prose instead of the shape asked for
- **THEN** its words are kept at low confidence, exactly as before

### Requirement: The hub tells a new player where to start

The system SHALL show one prominent line above the instrument select when no horn
is chosen, and a three-step "Start here" strip once one is, without restructuring
the tab.

#### Scenario: No instrument chosen
- **WHEN** the learner hub is shown with no instrument chosen
- **THEN** a single prominent line above the select says to pick the horn they
  play, so every tune opens in their written key

#### Scenario: An instrument chosen
- **WHEN** an instrument has been chosen
- **THEN** a three-step strip shows: pick your horn, start the lesson, just talk

### Requirement: One catalog and one count stay honest

The system SHALL describe every new action once in `tools/catalog.py`, SHALL
implement a handler for each on the page, and SHALL keep the test's tool count
equal to the catalog's.

#### Scenario: The count is 64
- **WHEN** the tests read the coach tool list
- **THEN** it holds 64 tools, including `record_take` and `show_visual`, with a
  page handler for each
