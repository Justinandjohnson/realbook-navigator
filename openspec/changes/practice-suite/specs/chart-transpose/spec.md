# Spec Delta

## Purpose

Re-spells a tune's chord changes into another key, written the way the player's instrument needs to
read it.

## ADDED Requirements

### Requirement: Transpose a tune's changes

The system SHALL produce a tune's changes in any of the twelve keys, using interval-correct spelling
(sharp keys spelled with sharps, flat keys with flats), and SHALL write the result in the written
pitch of the currently selected instrument (concert for C, transposed for Bb, Eb and bass clef).

#### Scenario: Transposing to another key

- **WHEN** the player asks for a tune's changes in, say, F
- **THEN** the system shows every chord of the tune re-spelled in F with correct accidentals

#### Scenario: Written pitch follows the instrument

- **WHEN** the player's instrument is Eb and the tune is in concert F
- **THEN** the changes are shown in the written key an Eb player reads, not the concert key

### Requirement: Render the transposed changes

The system SHALL render the transposed changes as a readable chord sheet the player can read on
screen, and SHALL keep the existing page and its download available alongside it.

#### Scenario: Showing the chord sheet

- **WHEN** a transposition is requested
- **THEN** the chord sheet for the new key is displayed with the tune's title, key and instrument
  named

### Requirement: Honest about the source of the changes

The system MUST label machine-read changes as machine-read, and where a tune has no readable changes
it SHALL say so rather than inventing chords.

#### Scenario: No changes available

- **WHEN** a tune has no machine-readable changes
- **THEN** the system says the changes could not be read for that page and does not show a
  transposition
