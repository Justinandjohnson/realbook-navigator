# Spec Delta

## Purpose

Two things a player relies on must never be approximated: which fingers make the note
they are looking at, and what key the chart is in. Both were being answered with a
near-miss - a bare note refused outright, and a sharp key shown as C - so this
capability makes the truth explicit on the route and on the page.

## ADDED Requirements

### Requirement: A bare note names the octaves it can be drawn in

When a note is asked for without an octave, the system SHALL refuse with one sentence
naming the written octaves the chart draws for that pitch class, and SHALL NOT pick an
octave on the player's behalf, because a saxophone fingering differs between octaves.

#### Scenario: A bare flat is answered with its octaves
- **WHEN** the fingering is requested for `Bb`
- **THEN** the answer is a refusal whose sentence names `Bb3`, `Bb4` and `Bb5`

#### Scenario: A full note still draws
- **WHEN** the fingering is requested for `Bb4`
- **THEN** an SVG schematic is returned

#### Scenario: A note the chart has no octave of
- **WHEN** the fingering is requested for a note outside the chart's range
- **THEN** the refusal is one plain sentence, never a traceback

### Requirement: The page states the octaves and the real range

The page's fingering answer SHALL explain, in one sentence, that the fingering depends
on the octave and list the spellings the chart has, and its range sentence SHALL be read
from the chart rather than written into the code.

#### Scenario: The coach's answer is a question, not a wrong picture
- **WHEN** the coach asks for a fingering for a bare note
- **THEN** the answer carries the octaves available, and no schematic is shown

#### Scenario: The range is the chart's own
- **WHEN** a note outside the chart is asked for
- **THEN** the sentence quotes the chart's own lowest and highest written note

### Requirement: The editor offers every key a chart can hold

The editor's key control SHALL offer every key spelling the chart model accepts, and
SHALL always include the chart's own key, so seeding a tune can never show one key while
the chart holds another.

#### Scenario: A sharp key survives the seed
- **WHEN** a chart in C# minor is opened in the editor
- **THEN** the key control reads `C#` and the minor box is ticked

#### Scenario: Every spelling is offered
- **WHEN** the key control is built
- **THEN** it holds all seventeen spellings the model accepts, sharps included
