# Spec Delta

## Purpose

A teacher who only hears a finished take can grade arithmetic. This capability
lets the coach hear the player *while they play*, answer a finished phrase, and
share one session with the player's own voice — without ever mistaking the horn
for speech.

## ADDED Requirements

### Requirement: One microphone serves the whole app

The system SHALL open the capture device in exactly one place and SHALL give the
same stream to the voice coach, the tuner, the drill and the ear.

#### Scenario: Two consumers, one device
- **WHEN** the ear is listening and the player starts the tuner
- **THEN** no second capture device is opened and both read the same stream

#### Scenario: The device is released when nobody needs it
- **WHEN** the last consumer releases the microphone
- **THEN** the device closes after a grace period and not before

### Requirement: The app hears what is played, continuously

The system SHALL detect notes from the live microphone with a pitch detector,
SHALL close a phrase after a short silence, and SHALL spell every note in the
player's written key.

#### Scenario: A phrase is heard
- **WHEN** the player plays four notes and stops
- **THEN** the app holds those four notes, their durations and their written
  names, and marks the end of the phrase

#### Scenario: Noise is not a phrase
- **WHEN** the microphone hears only room noise or a pitch too unclear to trust
- **THEN** no note and no phrase is produced

#### Scenario: Written key, always
- **WHEN** the player is on an E-flat instrument
- **THEN** a concert B-flat is reported as G, matching the page in front of them

### Requirement: A finished phrase reaches the coach as what was played

The system SHALL send each answered phrase into the live voice session as a text
item naming the notes, the duration and the target comparison when one exists,
and SHALL NOT send the phrase as audio.

#### Scenario: The coach answers the phrase
- **WHEN** a phrase finishes and the gate allows a turn
- **THEN** the coach receives the phrase as text and answers about those notes

#### Scenario: The coach is not interrupted mid-phrase
- **WHEN** a phrase is still sounding
- **THEN** no turn is started

#### Scenario: A drill supplies the targets
- **WHEN** the player is playing a drill and a phrase finishes
- **THEN** the phrase text says which targets landed and which note was missed

### Requirement: The coach never hears the horn as speech, or itself

The system SHALL disable the outgoing audio track while a phrase is sounding and
while the coach is speaking, and SHALL re-enable it otherwise.

#### Scenario: Playing is not talking
- **WHEN** the player plays into the microphone
- **THEN** the live session receives no audio for that phrase

#### Scenario: The coach does not answer itself
- **WHEN** the coach is speaking out loud
- **THEN** its own voice is not sent back into the session

#### Scenario: A question still goes through
- **WHEN** the player speaks and is not playing
- **THEN** the audio is sent and the coach answers

### Requirement: Practising does not end the conversation

The system SHALL keep the voice session alive while a drill is recording and
SHALL gate the microphone instead of stopping capture.

#### Scenario: Play a drill, then ask about a bar
- **WHEN** the player starts a drill while listening is on
- **THEN** the coach stays connected and can answer about the bar just played

### Requirement: One primary control, nothing to type

The Listen control SHALL be the single primary action of the dock, the record
control SHALL appear only while practising, and the Coach card SHALL offer level
and practice step as chips rather than dropdowns or text fields.

#### Scenario: The dock while idle
- **WHEN** the player is not practising
- **THEN** the dock shows Listen and Read page only, in one row

#### Scenario: Choosing a level and a step
- **WHEN** the player opens the Coach card
- **THEN** the levels are chips and the steps are chips drawn from that level,
  with the current choice marked, and nothing has to be typed

### Requirement: The dock never covers the page

The system SHALL reserve at least the height the dock occupies at the bottom of
every page.

#### Scenario: The last row is readable
- **WHEN** the player scrolls to the bottom of the Coach page
- **THEN** the final row is fully visible above the dock

### Requirement: The surfaces read as iOS 26 material

The system SHALL render its panels with real background blur, a hairline border,
a specular top highlight and concentric corner radii, and SHALL keep an opaque
fallback where blur is unsupported.

#### Scenario: A card over the page
- **WHEN** a card sits above the page background
- **THEN** the background is visibly blurred through it and the edge carries a
  hairline and a highlight
