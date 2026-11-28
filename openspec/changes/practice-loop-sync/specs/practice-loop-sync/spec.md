# Spec Delta

## Purpose

A practice step should behave like a teacher standing next to the player: you
play, you see your pitch while you play, the teacher hears the take, and you get
one short answer with a decision attached. This capability joins the recorder,
the tuner and the ear into that single loop.

## ADDED Requirements

### Requirement: The pitch is visible while the player plays

While a drill is recording, the system SHALL show the live detected note, its
frequency and its distance from the centre of the pitch, and SHALL close that
display when the recording ends.

#### Scenario: Recording shows the live note
- **WHEN** a drill step is recording
- **THEN** the panel shows the current note name, its frequency and whether it
  is sharp, flat or in tune

#### Scenario: The display closes with the take
- **WHEN** the recording stops
- **THEN** the live pitch display stops and clears

### Requirement: Every take is judged by listening, without being asked

After a try has been transcribed and graded, the system SHALL send the take to
the audition route automatically and render the answer in the drill panel, with
no extra action from the player.

#### Scenario: One try produces one judgment
- **WHEN** a drill try finishes transcription
- **THEN** the take is judged and a teacher card appears without the player
  pressing a judge button

#### Scenario: The card says what to do next
- **WHEN** the teacher card is shown
- **THEN** it carries the grade, the ear's heard summary and verdict, the one
  thing to work on, and an explicit do-it-again or move-on conclusion

### Requirement: A silent ear never blocks practice

When the ear cannot answer, the system SHALL say why in plain words, SHALL state
that the transcript grade still stands, and SHALL continue the drill.

#### Scenario: The judge refuses
- **WHEN** the audition route returns an error
- **THEN** the card prints the reason and the drill continues on the transcript
  grade alone

### Requirement: The judgment outlives the browser

The drill result recorded to the drill log SHALL carry the ear's verdict.

#### Scenario: The log keeps the verdict
- **WHEN** a judged try is logged
- **THEN** the stored result carries the ear's answer alongside the grade

## Honesty

The ear is an opinion, not a measurement: two judgments of one take can differ,
and pitch naming on synthetic tones was measured a whole tone off. The card
therefore always prints the ear's own confidence.
