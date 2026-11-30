# explain-simply

## ADDED Requirements

### Requirement: Any term can be explained in plain words
The app SHALL offer a coach action that takes a topic in the player's own words
and puts an explanation on screen: one or two sentences of meaning, one everyday
comparison, and one thing to try. The explanation SHALL assume no theory.

#### Scenario: asked to explain a chord
- **WHEN** the player asks what a ii-V-I is and the coach calls `explain`
- **THEN** a card appears with the plain meaning, a comparison, and the notes of
  the chords asked for, and the coach says one sentence aloud about it

### Requirement: The facts on the card come from the app, not from the model
When the explanation concerns a chord or a scale, the notes SHALL be read from
the same code that draws them (`/api/visual` with `fmt=json`), and the card SHALL
offer to play those notes.

#### Scenario: a chord is named on the card
- **WHEN** `explain` is called with `chord: D-7` on an E flat instrument
- **THEN** the card lists the written notes the drawing code produces and a
  **Hear it** button sounds exactly those notes

### Requirement: The coach is told how to explain, not merely to be clear
The coach instructions SHALL state: assume no theory; define each term the first
time in six words or fewer; one everyday comparison; one example from what is on
screen; three spoken sentences at most; the full version goes on the card; and
understanding is checked by asking the player to play the thing.

#### Scenario: the player says "explain like I'm 15"
- **WHEN** that request reaches the coach
- **THEN** the instructions require the plain form above rather than a lecture,
  and require the card when more than three sentences are needed

### Requirement: An explanation never claims a card it did not show
`explain` SHALL report where the card went (the chart pane or the coach tab) and
SHALL say so plainly when there is nowhere to put it.

#### Scenario: nothing open and the coach tab is available
- **WHEN** `explain` is called with no chart open
- **THEN** the card is placed on the coach tab and the action reports
  `shown: 'the coach tab'`
