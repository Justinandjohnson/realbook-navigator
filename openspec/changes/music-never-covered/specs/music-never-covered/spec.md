## ADDED Requirements

### Requirement: The music is never covered by the floating controls

The page picture SHALL be sized against the room the floating controls leave, measured when it draws, and SHALL never extend behind the record dock or the listen strip.

#### Scenario: A chart is open with the dock and the strip on screen

- **WHEN** a chart is open and the record dock and listen strip are visible
- **THEN** the bottom of the page picture is above the dock's content top, and above the strip's top when that is higher

#### Scenario: The controls change size

- **WHEN** the dock grows or shrinks (a recording starts or stops, the heard line wraps, links appear or leave), or the window is resized
- **THEN** the picture is re-fitted without the player doing anything

#### Scenario: A chart is zoomed

- **WHEN** the player has zoomed the chart
- **THEN** the picture is not capped, because the player asked to see it large

### Requirement: The measured room is the dock's content, not its box

The floor the music may reach SHALL be the dock's content top - its box top plus its top padding - and the listen strip's top when that is higher, because the dock's box reaches the bottom edge and its padding is what reserves space for the strip.

#### Scenario: The rail is on

- **WHEN** the listen strip is displayed
- **THEN** the floor is the strip's top, so the music stops short of both the strip and the dock content above it

#### Scenario: The rail is off

- **WHEN** no strip is displayed
- **THEN** the floor is the dock's content top alone

### Requirement: The picture can always be scrolled clear

The chart body's bottom padding SHALL be set from the measured floor, so that the whole page can be brought above the floating controls by scrolling.

#### Scenario: A page taller than the room

- **WHEN** a page is taller than the measured room
- **THEN** the body has at least the height below the floor as bottom padding, and scrolling reaches the end of the page above the controls
