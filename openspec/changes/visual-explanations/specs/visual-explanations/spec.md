# visual-explanations

## ADDED Requirements

### Requirement: An explanation of a chord or scale is drawn

The plain-words card SHALL show the app's own picture of the thing being
explained before it shows any prose, whenever the coach names a chord or a
scale. The picture SHALL be the same drawing `/api/visual` serves, so the
keyboard, the staff, the note names and the degree of every tone cannot drift
from the notes the card can sound.

#### Scenario: A player asks what A7 is
- **WHEN** the coach explains a chord with `explain`
- **THEN** the card contains a keyboard with the four keys filled and named, a
  staff with the same four notes, and the words root, 3rd, 5th and 7th
- **AND** the note chips show the written pitch of the player's book

### Requirement: The words are an annotation, not the explanation

The card SHALL keep the coach's prose to one short sentence, at most one
comparison and at most one thing to try. It SHALL NOT list the notes in words
when the picture already names them.

#### Scenario: The card is read at a glance
- **WHEN** the card is rendered
- **THEN** the picture is the largest element and every sentence is one line or
  two at the pane's width

### Requirement: The chord is named in the pitch the player reads

The coach SHALL name a chord the way the card's picture labels it - the written
pitch of the player's own edition - and SHALL NOT name it in concert pitch when
those differ.

#### Scenario: An E-flat horn player asks about A7
- **WHEN** the card is drawn for an E-flat instrument
- **THEN** the picture and the card's label read F#7, and the coach's spoken
  sentence uses that name
