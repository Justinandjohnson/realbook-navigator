# Spec Delta — `chord-grid-view`

## Purpose

Show a tune's bar-gridded chart as a plain DOM grid beside the scanned page, so
bars can be read, counted and highlighted without a second geometry of its own.

## ADDED Requirements

### Requirement: A view toggle swaps the scan and the grid

The chart sheet SHALL offer a toggle between the scanned page (as today) and a
chord grid. The grid SHALL lay bars out in rows, show each bar's chord, label the
start of each section and number the bar at the start of each row.

#### Scenario: Switching views

- **WHEN** the player toggles to the grid on a tune that has a grid
- **THEN** the grid is shown in place of the scan, with the bars in order and the
  section labels where the sections begin

#### Scenario: A tune with no grid

- **WHEN** the player toggles to the grid on a tune that has no grid
- **THEN** the sheet says plainly that there is no grid for this page and leaves
  the scan available

### Requirement: The grid transposes exactly as the scan does

A chord SHALL read in the grid at the same transposition the scan uses for the
current instrument. Switching instrument SHALL move both views by the identical
interval.

#### Scenario: The interval holds across instruments

- **WHEN** one chord is read in the grid at two different instruments
- **THEN** the interval between them is the same interval the scan view uses for
  those instruments

### Requirement: Highlights land on the right bar

Bar highlights set through the existing annotation and chart-sync paths SHALL mark
the same bar in the grid as in the scan, using the existing geometry rather than a
new calculation.

#### Scenario: A highlighted range

- **WHEN** bars N through M are highlighted through the existing path
- **THEN** exactly those bars are marked in the grid

### Requirement: Nothing existing changes

The toggle, the grid and the highlight reuse SHALL NOT change the behaviour of the
scan view, the player, the transport, the transpose picker or the annotations when
the grid is not selected.

#### Scenario: No regression with the grid unselected

- **WHEN** the app is used with the grid never selected
- **THEN** every existing view and control behaves exactly as before
