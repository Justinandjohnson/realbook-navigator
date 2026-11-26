# Spec Delta — `arrangement-engine`

## Purpose

Turn a bar-gridded chart and one of the app's own styles into a Standard MIDI File
together with an exact, computed bar map, so the app can be the band and so every bar's
time is known because we generated it — deterministically, for a fixed seed.

## ADDED Requirements

### Requirement: Grid and style become a MIDI file

The engine SHALL accept the bar-gridded chart model as a plain interface — a chart
`{key, minor, style, tempo, time, sections[], bars[]}` where each bar carries
`{section, cells[], repeat, ending, final, rehearsal}` and each cell carries
`{beat, chord}` — together with a style id and options, and SHALL produce a Standard MIDI
File (format 1, 480 ticks per quarter) holding separate harmony, bass, drums and click
parts. The engine MUST NOT require any `songbook` code or file to exist, and MUST NOT
reach the network or the vision path.

#### Scenario: A valid grid renders

- **WHEN** a valid grid and a known style are arranged
- **THEN** the result is MIDI bytes beginning `MThd` with format 1 and 480 ticks per
  quarter, and each bar's cells are voiced inside that bar's span

#### Scenario: The engine needs nothing from `songbook`

- **WHEN** the engine is arranged with only a plain chart dict
- **THEN** it produces a MIDI file without importing or reading any `songbook` module

### Requirement: The result is deterministic for a fixed seed

Given the same grid, style, options and seed, the engine MUST produce byte-identical MIDI
and an identical bar map. Variation between runs is permitted only through the seed.

#### Scenario: The same seed reproduces exactly

- **WHEN** the same grid, style, options and seed are arranged twice
- **THEN** the two MIDI files are byte-identical and the two bar maps are equal

#### Scenario: A different seed may vary but stays valid

- **WHEN** the same grid is arranged with a different seed
- **THEN** the result is still a valid MIDI file with the same bar count and tempo map

### Requirement: The bar map is computed, not tapped

The engine SHALL return, with the MIDI, exactly one map entry per rendered bar, giving
that bar's start time in seconds derived from the tempo map, so a loop or a highlight can
name bars without anyone tapping them.

#### Scenario: Every bar has a computed start time

- **WHEN** a grid of N bars is arranged at a fixed tempo and time signature
- **THEN** the map has N entries, the first start time is the end of the count-in (zero
  when there is no count-in), the spacing between consecutive entries is the bar length
  implied by the tempo, and the times are non-decreasing

### Requirement: Chord symbols become pitches

The engine SHALL interpret a chord token as a root plus a quality and SHALL voice it to
MIDI pitches within a style's range. A token the engine does not recognise SHALL be
skipped — the bar is left as it was — rather than aborting the render or inventing a
chord.

#### Scenario: A known chord is voiced

- **WHEN** a bar carries a chord the engine knows
- **THEN** the harmony part sounds that chord's chord tones within the bar

#### Scenario: An unknown chord is skipped

- **WHEN** a bar carries a token the engine does not recognise
- **THEN** the render still completes, the bar contributes no harmony notes, and no
  traceback is raised

### Requirement: Fills land only on repeat and final barlines

A drum fill SHALL be emitted only into a bar marked as a repeat end (`repeat`) or as the
final bar. A single (unmarked) bar MUST NOT receive a fill.

#### Scenario: A fill goes into the final bar

- **WHEN** a grid whose last bar is marked final is arranged
- **THEN** the drums part carries a fill in that bar

#### Scenario: A plain bar gets no fill

- **WHEN** a grid has an unmarked interior bar
- **THEN** no fill is emitted into that bar

### Requirement: Exactly six styles, honestly done

The engine SHALL ship exactly six styles — Medium Swing, Up-Tempo Swing, Ballad, Bossa
Nova, Samba and Jazz Waltz — each with its own default tempo, time signature, feel and
harmony/bass/drum pattern maps, authored by us. The style content MUST NOT be copied from
any vendor. A style id that is not one of the six SHALL be refused with a plain message.

#### Scenario: Six styles are offered

- **WHEN** the available styles are listed
- **THEN** exactly six are returned, and each carries a name, a default tempo, a time
  signature and a feel

#### Scenario: An unknown style is refused

- **WHEN** an arrangement is requested with a style id that is not one of the six
- **THEN** it is refused with a plain message and no MIDI is produced
