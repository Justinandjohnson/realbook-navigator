# Spec Delta

## Purpose

Optionally ties the playing recording to the printed chart, so the bars being heard are highlighted
on the page while a loop or a play-through runs.

## ADDED Requirements

### Requirement: Author a bar-to-time map

The system SHALL let the player record the time at which each bar begins while the recording plays,
and SHALL store that map against the tune's recording. The system SHALL allow the map to be
re-authored, replaced, and deleted.

#### Scenario: Marking bars while listening

- **WHEN** the player marks the current position as the start of the next bar while the recording plays
- **THEN** the system stores that time for that bar and moves to waiting for the following bar

#### Scenario: Re-authoring a map

- **WHEN** a map already exists and the player starts authoring again
- **THEN** the existing map is replaced by the new one once it is saved

### Requirement: Highlight the bars being played

When a bar-to-time map exists, synchronisation is switched on, and the recording is playing, the
system SHALL highlight the bar currently sounding on the chart, and SHALL keep the highlight
correct when the playback speed changes.

#### Scenario: Following a play-through

- **WHEN** a tune with a map plays with synchronisation on
- **THEN** the highlighted bar advances in step with the recording

#### Scenario: Following a loop

- **WHEN** an A→B loop plays with synchronisation on
- **THEN** the highlight repeats over exactly the looped bars and no others

#### Scenario: Tempo change keeps the highlight correct

- **WHEN** the player changes speed while synchronisation is on
- **THEN** the highlight continues to mark the bar actually sounding

### Requirement: Synchronisation is optional and honest

Synchronisation SHALL be off unless the player turns it on. When it is on but no bar-to-time map
exists for the recording, the system SHALL say so and MUST NOT display a highlight.

#### Scenario: Default off

- **WHEN** a chart is opened
- **THEN** no bar highlight is shown until the player turns synchronisation on

#### Scenario: No map available

- **WHEN** the player turns synchronisation on for a recording with no map
- **THEN** the system explains that no bar map has been made yet and offers to start one, and shows no
  highlight
