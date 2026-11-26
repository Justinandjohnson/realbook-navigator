# Spec Delta

## Purpose

A player who practises from a chart often wants to take the tune somewhere else:
a DAW, a notation program, a looper. Today the app exports the whole
arrangement, in concert pitch, and the player has to strip it down. This
capability adds the one thing they actually asked for: their own part, on one
track, in their own written key, as a Standard MIDI File another program opens.

## ADDED Requirements

### Requirement: A named part is exported as its own file

When a part is named in the export request, the system SHALL return a Standard
MIDI File that contains the conductor information and exactly ONE musical track
for that part, and SHALL NOT include the count-in click or any other
instrument's track.

#### Scenario: The sax part is one track
- **WHEN** a chart is exported with `part` set to the sax
- **THEN** the file is a format-1 Standard MIDI File whose header declares two
  tracks, and the second track is the only one carrying notes

#### Scenario: No other instrument leaks in
- **WHEN** a part is exported
- **THEN** the file holds no drum-channel events and no note belonging to
  another part of the arrangement

### Requirement: The part is written in the player's own key

The horn's part SHALL be voiced in the written key of the named instrument, using
the app's own concert-to-written interval table so the part agrees with the key
the changes view and the notation show, and the conductor track's key signature
SHALL be the written key's signature.

#### Scenario: An E flat instrument reads its own key
- **WHEN** a chart in concert B flat is exported for the E flat instrument
- **THEN** the key signature written into the file is the written key's, and the
  chord symbols carried on the track are the written ones, not the concert ones

#### Scenario: A concert instrument is unchanged
- **WHEN** a chart is exported for a concert-pitch instrument
- **THEN** the written part equals the concert part, because the move is zero

### Requirement: Each bar says what it is

The part's track SHALL carry, at each bar, a marker holding that bar's written
chord symbol, so the file is readable in a program that shows markers, and a bar
with no chord SHALL carry no marker rather than an invented one.

#### Scenario: Markers name the changes
- **WHEN** a part is exported for a chart whose first bar is a single chord
- **THEN** the track holds a marker at that bar whose text is that bar's written
  chord symbol

#### Scenario: An empty bar invents nothing
- **WHEN** a bar holds no chord
- **THEN** no marker is written for it

### Requirement: An unknown part or instrument is refused plainly

The system SHALL refuse a part it does not write, and a part that needs an
instrument the app does not know, in one plain sentence, and SHALL NOT fall back
to another part or another key.

#### Scenario: A part the app does not write
- **WHEN** an export names a part the app does not produce
- **THEN** the request is refused with a sentence naming the parts the app does
  write

#### Scenario: An instrument the app does not know
- **WHEN** the sax part is requested for an instrument key the app does not know
- **THEN** the request is refused with a sentence naming the instrument, and no
  file is written

### Requirement: The whole-chart export is unchanged

An export that names no part SHALL return the same tracks and the same musical
content it returned before this capability existed, and SHALL stay deterministic,
so an existing caller's file and its tests are untouched. A Standard MIDI File
requires every event to be preceded by its delta-time, and the track-name event
was written without one; that correction is part of this capability, so the
whole-chart bytes differ from the old file by exactly that leading delta-time
byte on every track and by nothing else.

#### Scenario: No part named
- **WHEN** a chart is exported twice with no part named
- **THEN** both files are byte-identical to each other, and each differs from the
  file the app produced before this capability only by the added delta-time byte
  that begins every track

#### Scenario: A legal file
- **WHEN** the whole-chart file is read by a strict importer
- **THEN** every track begins with a delta-time byte and the track parses

### Requirement: The part says what it is

The system SHALL make plain that a chart carries changes rather than a horn line,
so the exported sax part is the tune's changes voiced for the player, and the
editor's export control SHALL name the part it will write.

#### Scenario: The control names the part
- **WHEN** the editor's MIDI export control is shown
- **THEN** it names which part it will write, defaulting to the instrument
  already chosen in the app

#### Scenario: The limit is stated
- **WHEN** a part is exported
- **THEN** the app states that the file is the tune's changes for that
  instrument, not a transcribed melody
