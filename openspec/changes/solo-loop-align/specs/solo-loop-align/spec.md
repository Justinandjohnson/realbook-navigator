# Spec Delta

## Purpose

A take recorded over a loop region must be notated on the chart bars that loop
covers, with those bars' changes, and the loop's declared span — not the notes
that happen to be audible — must be the take's length.

## ADDED Requirements

### Requirement: A looped take is placed on the chart bars the loop covers

When a take carries a loop region given as chart bar numbers, the system SHALL
align the take to exactly those bars of the tune's own grid, and SHALL number the
written measures from the loop's first bar.

#### Scenario: eight bars of a 32-bar chart
- **WHEN** a take covers bars 9 to 16 of a 32-bar chart and the chart has a grid
- **THEN** the result reports `align` = "grid", `grid_bars` = 32, the written
  measures are the 8 looped bars, and the aligned bar range names 9 to 16

#### Scenario: the changes above the stave are the looped bars' changes
- **WHEN** a looped take is aligned
- **THEN** the chords written above the stave are the changes of the looped bars,
  read through the same path `/api/changes` moves the printed changes with, and
  the number of written measures equals the loop's span

#### Scenario: the loop's own bar times are used, not the page's absolute times
- **WHEN** the page sends the loop's bar times rebased to the take's start
- **THEN** the take's notes are snapped to those times, so a note on the loop's
  first bar is written in the first written measure and not on bar 1 of the tune

### Requirement: The declared loop span is the take's length

When a loop region is declared, the system SHALL take the loop's span as the
take's length, so a take that ends in trailing silence is not refused for
reading short.

#### Scenario: a take that stops playing early
- **WHEN** the loop covers 16 bars and the take stops playing after 12, with
  silence to the end
- **THEN** the take is aligned (not refused), and the reading of the take's own
  length does not by itself cause a refusal

#### Scenario: a take that runs past the loop
- **WHEN** the take's own reading is longer than the loop's span
- **THEN** the take is refused in one plain sentence that names the span and the
  reading, and no chords are printed

### Requirement: A loop that the chart cannot cover is refused plainly

When a loop names bars the chart does not have, the system SHALL refuse the take
in one plain sentence rather than aligning it to something else.

#### Scenario: the loop is outside the chart's bars
- **WHEN** a loop names a bar beyond the chart's last bar, or a range that is
  inverted
- **THEN** the take is refused in one plain sentence and nothing is invented

#### Scenario: the page has no grid
- **WHEN** a looped take is posted for a page with no bar grid
- **THEN** the take is still notated on the take's own bars, and the result says
  that no chart grid was read for that page

### Requirement: The pane names the bars it aligned to

The system SHALL report which bars a looped take was aligned to, so the pane can
name them and the result carries the looped range as its own keys.

#### Scenario: the result is shown
- **WHEN** a looped take has been aligned
- **THEN** the "Your solo" pane names the tune, the page and the bar range the
  take was aligned to, and the result carries the looped bar range as its own
  keys
