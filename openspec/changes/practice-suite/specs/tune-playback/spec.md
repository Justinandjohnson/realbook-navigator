# Spec Delta

## Purpose

Lets a player attach a recording of a tune and work it: play, change speed without changing pitch,
and repeat one section over and over.

## ADDED Requirements

### Requirement: Attach an audio file to a tune

The system SHALL let the player choose or drop an audio file (MP3, M4A, WAV, AIFF, FLAC or OGG) for
the tune currently open, and SHALL remember that file for that tune across restarts.

#### Scenario: Attaching a file

- **WHEN** the player picks or drops a supported audio file while a tune is open
- **THEN** the system stores it against that tune and shows the transport ready to play

#### Scenario: Unsupported file

- **WHEN** the player picks a file that is not a supported audio type
- **THEN** the system refuses it and says plainly that the file is not playable audio

#### Scenario: Tune with no audio

- **WHEN** the player asks to play a tune that has no attached audio
- **THEN** the system says that no recording is attached yet and offers to add one

### Requirement: Playback transport

The system SHALL provide play and pause, a position indicator, a seek control that jumps to any
point, and the total duration of the attached recording.

#### Scenario: Play and pause

- **WHEN** the player presses play
- **THEN** the recording plays from the current position and the indicator advances
- **WHEN** the player presses pause
- **THEN** the recording stops at that position and resumes from it on the next play

#### Scenario: Seeking by bar

- **WHEN** a bar-to-time map exists for the recording and the player selects a bar
- **THEN** playback moves to that bar's start time

### Requirement: Change speed without changing pitch

The system SHALL offer a playback speed range of at least 0.5× to 1.5×, and changing the speed MUST
NOT change the pitch of the recording. The current position MUST be preserved when the speed
changes, and any active loop MUST continue to loop correctly at the new speed.

#### Scenario: Slowing down

- **WHEN** the player sets the speed to 0.75× while a tune is playing
- **THEN** the recording continues from the same position, slower, at the original pitch

#### Scenario: Loop survives a speed change

- **WHEN** an A→B loop is active and the player changes the speed
- **THEN** the loop keeps repeating the same section, at the new speed

### Requirement: Loop one section (A→B)

The system SHALL let the player define a loop with a start and an end, set either by bar number or
by dragging on the recording's timeline, and SHALL repeat that section continuously while looping is
on. The player MUST be able to clear the loop, and MUST be able to set it without a bar-to-time map
existing (in which case it is set in seconds).

#### Scenario: Looping a bar range

- **WHEN** the player sets the loop to bars 3 to 7 and turns looping on
- **THEN** playback repeats bars 3 to 7 continuously until looping is turned off

#### Scenario: Loop announcement

- **WHEN** a loop is set
- **THEN** the system states the loop in bars, so the player can confirm the range without looking

#### Scenario: Clearing the loop

- **WHEN** the player clears the loop
- **THEN** playback runs on past the former loop end
