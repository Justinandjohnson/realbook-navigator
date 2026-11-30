# Spec Delta

## Purpose

A player learns a chord by seeing it and hearing which note is the third. The
coach should never name notes it does not also draw.

## ADDED Requirements

### Requirement: The coach can draw an arpeggio

The system SHALL draw a chord's tones one after another as an arpeggio, on a
piano keyboard and a staff, with each tone named by its degree, in the player's
written key.

#### Scenario: A major seventh arpeggio
- **WHEN** a picture is requested for the arpeggio of a chord
- **THEN** the staff carries one note per chord tone in order, each labelled
  root, 3rd, 5th or 7th, and the piano marks the same tones

#### Scenario: An unusable symbol is refused plainly
- **WHEN** the arpeggio value is not a chord symbol
- **THEN** the request is refused with one sentence naming what to give instead

### Requirement: The coach can draw notes it names

The system SHALL draw an explicit list of written notes exactly as given, in
order, on a piano keyboard and a staff, and SHALL NOT transpose that list,
because those notes are already in the player's written key.

#### Scenario: Four named notes
- **WHEN** the value is four written notes
- **THEN** the staff carries four note heads in that order and each note is
  labelled by the name that was given

#### Scenario: A note that is not a note
- **WHEN** one token of the list is not a note name
- **THEN** the request is refused with one sentence naming the bad token

### Requirement: The picture says what it means in plain English

Every chord and arpeggio picture SHALL carry a caption that names the chord's
notes in order with their degrees, and one sentence saying what to do with them,
so the player can read the picture without knowing the symbols.

#### Scenario: The caption names the degrees
- **WHEN** a chord picture is drawn
- **THEN** the caption lists each note beside its degree and describes the
  exercise in one sentence

### Requirement: Drawing does not destroy what is already on screen

Showing a picture while a page is open SHALL add the picture to the reference
pane without discarding the text already there, and SHALL bring it into view.

#### Scenario: A book page keeps its own text
- **WHEN** a picture is shown while a book page is open
- **THEN** the pane holds both the picture and the page's own drill text, with
  the picture at the top and scrolled into view

### Requirement: The coach draws before it talks

The coach's instructions SHALL require a picture whenever it names notes,
intervals or chords for the player to practise, and SHALL NOT permit describing
that material in words alone.

#### Scenario: Naming notes forces a picture
- **WHEN** the coach is about to name notes to practise
- **THEN** it draws them in the same turn, and the drawn value is the material
  it named
