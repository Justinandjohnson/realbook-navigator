# floating-bottom-rail

## ADDED Requirements

### Requirement: The page of music keeps its height

The bottom controls MUST float. The listen strip MUST NOT be a flex row inside
the sheet, and opening a chart MUST give the panes the full height between the
header and the bottom of the window.

#### Scenario: A tune is opened

- **WHEN** a chart is opened and its listen links are shown
- **THEN** the strip is positioned absolutely against the bottom edge of the
  sheet, and the panes measure the full remaining height.

### Requirement: The bottom controls never overlap each other

The listen strip, the voice dock and the player bar MUST stack, with a visible
gap between the lowest control and the bar below it.

#### Scenario: Links and the dock are both on screen

- **WHEN** the listen strip is showing and the voice dock is visible
- **THEN** the lowest dock control sits above the top of the strip.

#### Scenario: The player bar appears

- **WHEN** the player bar is displayed while the strip is showing
- **THEN** the bar sits above the strip and the dock controls sit above the bar.

### Requirement: Nothing is permanently hidden behind the controls

The chart body MUST carry enough bottom padding that its last system can be
scrolled above the dock and the strip.

#### Scenario: The chart is taller than the window

- **WHEN** the page of music is taller than the space between the header and the
  bottom controls
- **THEN** the body scrolls, and scrolling to its end leaves the last system
  clear of the floating controls.

### Requirement: The rail goes when the chart does

Closing the chart MUST remove the rail and restore the dock's normal position,
so the search screen has no reserved band at the bottom.

#### Scenario: The chart is closed

- **WHEN** the sheet is closed
- **THEN** the strip is emptied, the floating state is removed from the body, and
  the dock returns to the bottom edge.
