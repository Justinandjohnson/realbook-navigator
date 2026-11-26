# Spec Delta — `band-practice`

## Purpose

Bake the practice features of the plan into the rendered track itself — per-chorus
auto-transpose, an auto tempo-increase, a mix panel, a count-in and A4 tuning — so the
band gets harder as the player repeats the form, and so the player can quiet a part or
tune to an instrument other than A 440.

## ADDED Requirements

### Requirement: Per-chorus auto-transpose

The engine SHALL accept a semitone-per-chorus value and SHALL render the form once per
chorus, transposing each chorus by that many semitones and continuing through the twelve
keys rather than running off the top. With a value of zero the choruses are not
transposed.

#### Scenario: Each chorus moves up

- **WHEN** a grid is arranged with two choruses and a one-semitone auto-transpose
- **THEN** the second chorus's chords are one semitone above the first, and the bar map
  carries both choruses' bars

#### Scenario: Zero leaves the key alone

- **WHEN** a grid is arranged with an auto-transpose of zero
- **THEN** every chorus is in the grid's own key

### Requirement: Auto tempo-increase

The engine SHALL accept a BPM-per-chorus value (between 1 and 20) and SHALL raise the
tempo by that amount each chorus. The tempo map and the computed bar times SHALL reflect
the increase, so the later choruses are faster and their bars are shorter.

#### Scenario: The later chorus is faster

- **WHEN** a grid is arranged with two choruses and an eight-BPM tempo increase
- **THEN** the second chorus's tempo is eight BPM higher and its bars are correspondingly
  shorter in the map

### Requirement: A mix panel

The engine SHALL accept options that mute the bass and mute the drums. A muted part SHALL
be omitted from the arrangement, and the remaining parts SHALL still form a valid band
track.

#### Scenario: Muting the bass drops the bass part

- **WHEN** a grid is arranged with the bass muted
- **THEN** the arrangement contains no bass part, and it is still a valid MIDI file with a
  bar map

#### Scenario: Muting the drums drops the drum part

- **WHEN** a grid is arranged with the drums muted
- **THEN** the arrangement contains no drum part

### Requirement: A count-in

The engine SHALL accept a count-in of zero, one or two bars and, when set, SHALL sound
clicks in the count-in bars before the first tune bar. The count-in bars MUST NOT be
counted as tune bars in the bar map: the map's first entry SHALL be the first tune bar,
starting after the count-in.

#### Scenario: One bar of count-in plays before the tune

- **WHEN** a grid is arranged with a one-bar count-in
- **THEN** clicks sound for one bar before the first tune bar, and the map's first bar
  starts after that count-in

#### Scenario: No count-in begins on the first bar

- **WHEN** a grid is arranged with no count-in
- **THEN** the map's first bar starts at zero seconds

### Requirement: A4 tuning

The engine SHALL accept an A4 reference frequency in the range 415–466 Hz and SHALL write
it into the MIDI as a master-tuning event, so the whole band is tuned to it. An A4 of
440 Hz SHALL be the neutral (no-shift) value.

#### Scenario: A non-standard A4 is written into the track

- **WHEN** a grid is arranged with an A4 of 415 Hz
- **THEN** the MIDI carries a master-tuning event shifting the band flat by the
  corresponding number of cents

#### Scenario: A4 440 is neutral

- **WHEN** a grid is arranged with an A4 of 440 Hz
- **THEN** no tuning shift is applied
