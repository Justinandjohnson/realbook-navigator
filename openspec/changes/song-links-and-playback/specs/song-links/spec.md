# song-links

## ADDED Requirements

### Requirement: Every tune and every book page shows a link

While a tune or a practice-book page is open, the app SHALL show at least one
link for it without being asked, and the first link SHALL be one that plays or
plays along with the music. The link strip SHALL remain visible when the
reference pane, the practice pane or any other side pane is open.

#### Scenario: A tune is opened

- **WHEN** a chart is open
- **THEN** a strip under the music carries a listen link and a play-along link
  named for that tune
- **AND** opening the practice pane does not remove the strip

#### Scenario: A practice-book page is opened

- **WHEN** a page of a method book is open
- **THEN** the same strip carries links named for that book and page

### Requirement: The coach can put a link on screen

`get_tracks` and `play_example` SHALL display the links they return as
clickable links in the app, in the sheet when a page is open and in the Coach
tab otherwise, and SHALL report that they were shown.

#### Scenario: The coach offers a link

- **WHEN** the coach answers with a link
- **THEN** the player can click it in the app
- **AND** no link is described that was not rendered

### Requirement: A link is never claimed without being shown

If the coach mentions a link, the app SHALL have rendered one in the same turn.

#### Scenario: The player asks for a YouTube link

- **WHEN** the player asks for the link for the page they are on
- **THEN** the strip holds a YouTube link for that page
