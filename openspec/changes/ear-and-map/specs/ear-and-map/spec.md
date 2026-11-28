# Spec Delta

## Purpose

A teacher who cannot hear the take can only grade arithmetic. This capability
lets the app hear a recording and judge how it sounded, and gives the app one
answer to "where do I do that?".

## ADDED Requirements

### Requirement: A recorded take can be judged by listening to it

The system SHALL send the recording itself, not only its transcription, to an
audio-capable model together with the tune's context, and SHALL return what was
heard and one concrete thing to fix.

#### Scenario: A take is judged from its audio
- **WHEN** the player asks how the last take sounded
- **THEN** the recording is sent for listening and the answer names what was heard
  (notes, range, time, tone) and a specific fix

#### Scenario: The verdict is kept with the take
- **WHEN** a take has been judged
- **THEN** the verdict is stored on that take and is returned with it afterwards

### Requirement: The ear refuses plainly when it cannot hear

The system SHALL refuse in one plain sentence when there is no recording, when no
key is configured, or when the listening service cannot answer, and SHALL NOT
invent a verdict.

#### Scenario: No take recorded
- **WHEN** a judgment is requested and no take exists
- **THEN** the request is refused with a sentence saying so

#### Scenario: The service is unreachable
- **WHEN** the listening service fails twice
- **THEN** the request is refused with a sentence naming the failure

### Requirement: The coach knows what it can hear

The coach SHALL state that it hears the player only on push-to-talk, and SHALL
offer to judge a recorded take instead of claiming it cannot judge at all.

#### Scenario: Asked how a take sounded
- **WHEN** the player asks "how did that sound?"
- **THEN** the coach judges the recorded take and reports what the ear heard

### Requirement: One directory says where everything is

The system SHALL serve a directory of the app's features with where each one
lives, and SHALL show that same directory on screen.

#### Scenario: Finding a feature
- **WHEN** the player opens the map
- **THEN** every feature is listed with the control to press and the route behind it

#### Scenario: The map is reachable
- **WHEN** a chart is open
- **THEN** the header carries a map button, and `?` opens the map from anywhere
