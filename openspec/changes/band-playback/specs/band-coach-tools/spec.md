# Spec Delta — `band-coach-tools`

## Purpose

Let the coach play the band and set its style, tempo and count-in, so the band is a
first-class thing the agent can drive — the same way it already drives the transport, the
metronome and the annotations.

## ADDED Requirements

### Requirement: The coach can play the band and set its options

The coach's fixed tool menu SHALL include `play_band`, `set_style`, `set_tempo` and
`count_in`, and each SHALL be handled by the browser's `window.Coach.act`. `play_band`
SHALL arrange, render and play the band for the tune on screen; `set_style` SHALL choose
one of the six styles; `set_tempo` SHALL set the band's tempo; `count_in` SHALL set the
count-in bars.

#### Scenario: The four tools are offered

- **WHEN** the coach's tool menu is enumerated
- **THEN** it contains `play_band`, `set_style`, `set_tempo` and `count_in`

#### Scenario: The coach plays the band

- **WHEN** the coach calls `play_band`
- **THEN** a band track is arranged, rendered and handed to the player, or a plain message
  says why it could not be

#### Scenario: The coach sets the style and tempo

- **WHEN** the coach calls `set_style` with one of the six styles, or `set_tempo` with a
  tempo
- **THEN** the band panel reflects the new style or tempo, and an unknown style is refused
  with a plain message

### Requirement: The coach can see the band state

The state the coach reads for the screen on view SHALL include the band: whether a band
track is present, its style, its tempo and its count-in, so the coach can answer "what is
the band doing" without guessing.

#### Scenario: The band state is readable

- **WHEN** the coach reads the screen
- **THEN** the state carries the band's style, tempo, count-in and whether a track is
  present

### Requirement: The tool count is asserted

The end-to-end test SHALL assert the coach's tool count and the presence of the four new
tool names, so the menu and the test cannot drift apart silently.

#### Scenario: The asserted count matches the menu

- **WHEN** the tool menu is enumerated in the test
- **THEN** its length equals the asserted count and all four new names are present
