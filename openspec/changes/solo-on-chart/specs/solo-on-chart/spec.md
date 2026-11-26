# Spec Delta

## Purpose

Aligning an existing monophonic solo transcription to a scanned tune's own bar
grid and printing that tune's chord changes above the stave, so the player reads
what they actually played over and bar *N* of the solo is bar *N* of the chart.

## ADDED Requirements

### Requirement: The solo is aligned to the tune's own bar grid

When a take names a tune, book and page whose page has a bar grid and the take is
in time, the server SHALL read that grid itself and lay the transcribed notes out
on the grid's own bars, so that a bar number in the result names the same bar as
the printed chart. The server SHALL NOT take the bar structure or the chords from
the request.

#### Scenario: A take over a tune that has a grid

- **WHEN** a take is submitted in time, naming a book and page whose page has a bar grid
- **THEN** the notes are quantised against the grid's bars, each note's bar number is the same bar as the printed chart, and the notation has one measure per grid bar

#### Scenario: The grid's own bar times are used where the grid has them

- **WHEN** the grid carries the bar times (or the request's bar map agrees with the grid's bar count)
- **THEN** those times are the ones the notes are snapped to, and the result says so

#### Scenario: The grid has no times

- **WHEN** the grid's bars carry no times
- **THEN** uniform bars are derived from the grid's bar count and the take's tempo, and the result says so

### Requirement: The tune's chords are printed above the stave

When a take is aligned to a grid, each grid bar's chord SHALL be written above
the solo's measure as a MusicXML harmony, in the key the player reads (the same
written key the solo's notes are spelled in), through the application's existing
harmony writer. A bar with no chord SHALL print no harmony, and a cell whose root
cannot be read as a note name SHALL print no harmony rather than an invented one.

#### Scenario: The changes are printed

- **WHEN** a take is aligned to a grid
- **THEN** each of the grid's chord cells appears above the measure it belongs to as a harmony, in the player's written pitch

#### Scenario: A bar with no chord

- **WHEN** a grid bar has no chord cell
- **THEN** no harmony is printed for that bar

#### Scenario: An unreadable cell

- **WHEN** a grid cell's chord cannot be read as a note name
- **THEN** no harmony is printed for that cell, and no chord is invented in its place

### Requirement: The alignment that was used is stated, never implied

The result of a solo SHALL state which alignment was used — the chart's grid, the
take's own bar map, or a uniform grid — and, when it aligned to a grid, SHALL name
the tune and the page it aligned to. It SHALL also give the counts behind the
choice.

#### Scenario: Aligned to a grid

- **WHEN** a take is aligned to a grid
- **THEN** the result names the tune and page, the number of bars, and the number of chord symbols printed

#### Scenario: Not aligned to a grid

- **WHEN** a take is not aligned to a grid
- **THEN** the result says which fallback was used instead, in one plain sentence

### Requirement: A take that cannot be aligned to the chart is refused plainly

The application SHALL refuse to align a take to a grid that does not fit it, in
one plain sentence, rather than silently squashing the take into the chart, and
SHALL still return the notation it can produce.

#### Scenario: No grid for the page

- **WHEN** a take names a page for which no bar grid can be read
- **THEN** the result says so in one plain sentence, and the existing free-time or bar-map notation is still returned

#### Scenario: The grid's measure count disagrees with the take's read

- **WHEN** the grid's bar count disagrees with the number of bars the take reads
- **THEN** the result says so, in one plain sentence naming both counts, and the tune's chords are not printed

#### Scenario: Free time

- **WHEN** a take is notated in free time
- **THEN** the notation keeps the played rhythm and the result states that any alignment to the chart is approximate

### Requirement: The aligned result is practised through the existing transport

The take SHALL keep playing through the application's one existing transport, with
its loop, pitch-preserving speed and transpose unchanged, and no second transport
and no change to the band's synth or player SHALL be introduced.

#### Scenario: Playing the aligned solo

- **WHEN** the aligned take is played
- **THEN** it plays through the existing transport, and the loop, the speed and the transpose are the ones already in use for any recording

### Requirement: One verified method, no fallback

The alignment SHALL use the application's existing transcriber, its existing grid,
its existing harmony writer and its existing notation renderer. It SHALL NOT add
a stem separator, a chord recogniser, or a second model, and it SHALL NOT
approximate an alignment it cannot make.

#### Scenario: No new model is introduced

- **WHEN** the change is inspected for a new model, a stem separator or a chord recogniser
- **THEN** none is present, and the note model remains the single vendored Basic Pitch model
