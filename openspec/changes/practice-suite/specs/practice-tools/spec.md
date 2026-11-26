# Spec Delta

## Purpose

Puts a metronome and a tuner inside the app, so a player needs nothing else beside the horn.

## ADDED Requirements

### Requirement: Metronome

The system SHALL provide a metronome with a settable tempo, a settable number of beats per bar, and
an accented first beat, which starts and stops on demand and keeps time steadily for long practice
sessions.

#### Scenario: Starting the metronome

- **WHEN** the player starts the metronome at 96 beats per minute in four-four
- **THEN** the system clicks 96 beats per minute with a stronger click on the first beat of each bar

#### Scenario: Steady time

- **WHEN** the metronome runs for several minutes
- **THEN** the beat stays aligned to real time and does not drift away from the set tempo

#### Scenario: Changing tempo while running

- **WHEN** the player changes the tempo while the metronome runs
- **THEN** the new tempo takes effect from the next beat without stopping the metronome

### Requirement: Tuner

The system SHALL provide a chromatic tuner that reads pitch from the microphone, shows the nearest
note name and how far off it is, and MUST NOT report a note when the sound is not clear enough to
identify. The system MUST stop using the microphone when the tuner is stopped.

#### Scenario: Tuning a note

- **WHEN** the player plays a steady note into the microphone with the tuner running
- **THEN** the system shows the note name and how many cents sharp or flat it is

#### Scenario: Silence or noise

- **WHEN** the tuner is running and there is only silence or indistinct noise
- **THEN** the system shows no note rather than a guess

#### Scenario: Microphone released

- **WHEN** the player stops the tuner
- **THEN** the microphone is released and no audio is captured
