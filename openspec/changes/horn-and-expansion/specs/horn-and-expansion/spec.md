# horn-and-expansion

## ADDED Requirements

### Requirement: A take is written in the player's own part

The app SHALL record which horn played a take, and SHALL use that horn for both
the note names and the drawn staff. When a take arrives without it, the app
SHALL use the horn the app is set to.

#### Scenario: An alto player records a take

- **WHEN** a take is assembled
- **THEN** the note names and the musicxml pitches are the same written pitch
- **AND** they are a major sixth above the concert pitch that was played

### Requirement: What is played is also drawn

Every control that plays notation SHALL draw those notes on a staff in the app
and light each note as it sounds.

#### Scenario: The player presses Hear it

- **WHEN** the player presses a Hear control on a picture, a read page or an
  expansion
- **THEN** the same notes appear as notation in the panel
- **AND** each note lights as it sounds

### Requirement: An expansion uses only the page's own notes

An expansion SHALL be built from the figure printed on the page, sequenced up
the key that page is written in. A page that cannot be read, or that does not
say its key, SHALL return no expansion and say why.

#### Scenario: A readable page is expanded

- **WHEN** the player asks to expand a readable page
- **THEN** the first bar is that page's own figure
- **AND** the following bars are that figure moved up the key
- **AND** the app says every note came from the page

#### Scenario: An unreadable page is expanded

- **WHEN** the page cannot be read
- **THEN** nothing is drawn or played
- **AND** the app says the page cannot be built on
