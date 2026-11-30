# notation-playback

## ADDED Requirements

### Requirement: Any notation on screen can be heard

Every notation the app puts on screen SHALL be playable: a drawn chord,
arpeggio, scale, interval or note list, the notes read from a page, and a drill
example. The notes played SHALL be the notes drawn, taken from the same code
that drew them.

#### Scenario: The coach draws an arpeggio

- **WHEN** the coach shows a chord, arpeggio, scale, interval or note list
- **THEN** the picture carries a Hear it control
- **AND** pressing it plays those notes in order

#### Scenario: A page has been read

- **WHEN** the page's bars have been read
- **THEN** the read block carries a Hear it control that plays the notes of the
  page's first bars

### Requirement: Playback is in the player's sounding pitch

The notes SHALL be played at concert pitch for the player's instrument, so an
E flat horn hears the pitch its written notes actually sound.

#### Scenario: An E flat player presses Hear it

- **WHEN** the player is on alto saxophone
- **THEN** the written notes are moved down by the horn's interval before they
  are sounded

### Requirement: An unreadable page is not invented

If a page cannot be read, the app SHALL offer no playback for it and SHALL say
that the page cannot be read rather than playing something.

#### Scenario: A page with no readable music

- **WHEN** the reader cannot read the page
- **THEN** no Hear it control is shown for that page
