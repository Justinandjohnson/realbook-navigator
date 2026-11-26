# Spec Delta — `chart-editor`

## Purpose

Edit a bar-gridded chart in place — the chord in any cell, and the tune's key,
tempo, style, time, sections and repeats — with every edit shown immediately and
kept, so a machine-read chart can be corrected and a new one written without
leaving the app.

## ADDED Requirements

### Requirement: The edited chart is the shared bar-gridded model

The editor SHALL operate on the bar-gridded chart model as a plain mapping:
`{id, title, composer, style, key, minor, tempo, time, sections[], bars[]}`,
where each bar is `{section, cells[], repeat, ending, final, rehearsal}` and each
cell is `{beat, chord, alternate}`. The editor MUST NOT require any other module
to exist to read or write that shape; the model is the interface.

#### Scenario: A well-formed model loads

- **WHEN** the editor is given a chart in that shape
- **THEN** every bar and cell is shown, in order, with each cell's chord, and
  the key, tempo, style, time and section labels are shown for the tune

#### Scenario: The editor does not reach outside the model

- **WHEN** the editor is used on a chart
- **THEN** it reads and writes only the keys of that shape and creates no other
  file to hold the chart

### Requirement: A chord can be changed, added, moved or deleted in a cell

The editor SHALL change the chord in an existing cell, and SHALL add, move and
delete a cell within its bar. A chord SHALL be validated as a chord symbol
(root, optional quality, optional slash bass) before it is stored; a symbol the
editor cannot parse MUST be refused with a plain message and MUST NOT be written
into the chart.

#### Scenario: Change a cell

- **WHEN** the chord in a cell is replaced with a valid chord
- **THEN** the cell holds the new chord, the grid shows it, and the saved chart
  holds it

#### Scenario: Add and delete a cell

- **WHEN** a cell is inserted after another, and a different cell is deleted
- **THEN** the bar holds the inserted cell in the chosen position and no longer
  holds the deleted one

#### Scenario: Move a cell

- **WHEN** a cell is moved one position earlier or later within its bar
- **THEN** the two cells swap order and the bar's other cells are unchanged

#### Scenario: A garbage chord is refused

- **WHEN** a chord that is not a chord symbol is set into a cell
- **THEN** it is refused with a plain message naming it, and the chart is
  unchanged

### Requirement: The tune's key, tempo, style, time, sections and repeats can be changed

The editor SHALL change the chart's key (major or minor), its tempo in beats per
minute, its style, its time signature, its section labels and where each section
begins, and each bar's repeat, ending, final-barline and rehearsal markings.

#### Scenario: Change key, tempo and style

- **WHEN** the key, the tempo and the style are each set to a new value
- **THEN** the chart reports the new key, tempo and style, and the grid shows the
  new key

#### Scenario: Sections are labelled and move

- **WHEN** a section letter is set at a bar and later re-set at another bar
- **THEN** the grid labels the section at the bar that carries it, and the
  earlier label is gone

#### Scenario: Repeats and endings

- **WHEN** a bar's repeat bracket or ending or final barline is set
- **THEN** the grid marks that bar, and the saved chart carries the marking

### Requirement: An edit is visible immediately and persists

Every edit SHALL be reflected in the grid at once, without a page reload or a
server round-trip, and SHALL be saved to the browser's own store so that it is
still there when the editor is reopened or the app is reloaded.

#### Scenario: An edit shows at once

- **WHEN** a chord is changed in a cell
- **THEN** the grid shows the new chord before any other action is taken

#### Scenario: An edit survives a reload

- **WHEN** a chart is edited and saved, and the editor is closed and reopened (or
  the page reloaded)
- **THEN** the grid shows the edited chart, not the original

### Requirement: The chart's shape is defended

The editor MUST hold the model's shape when it is given something else. A bar
that is not a list of cells, a cell without a chord, a tempo that is not a number
in range, or an id that would leave the store MUST be refused or repaired to a
documented default with a plain message, never a traceback and never a silently
corrupt chart.

#### Scenario: A malformed chart is refused or repaired

- **WHEN** the editor is given a chart whose bars are not lists, or whose tempo
  is a string, or whose key is empty
- **THEN** it either refuses the chart with a plain message or applies the
  documented default for that field, and it never returns a chart of the wrong
  shape as if it were valid

#### Scenario: A hostile id cannot leave the store

- **WHEN** a chart id such as `../../x` is used to save
- **THEN** it is refused and nothing is written outside the store

### Requirement: The coach can drive the editor

A coach tool SHALL exist to read the chart's grid and to make the editor's
changes (a chord, the key, the feel, a section), so the voice agent can correct a
chart the same way the player can. The tool's name SHALL exist in `COACH_TOOLS`
in `server.py` and as a `case` label in `window.Coach.act` in `static/index.html`
in the same change, and the tool-count assertion in `test_app.py` SHALL agree
with the list.

#### Scenario: The coach edits a chord

- **WHEN** the coach tool to edit a chord is called with a bar, a cell and a
  valid chord
- **THEN** the chart's cell holds that chord and the grid shows it

#### Scenario: The tool list agrees

- **WHEN** `COACH_TOOLS` and the `case` labels in `window.Coach.act` are compared
- **THEN** every tool name in one is handled by the other, and the count in
  `test_app.py` equals the number of tools

### Requirement: Nothing existing changes with the editor closed

The editor pane, its header button and its store SHALL NOT change the behaviour
of the scan view, the player, the transport, the transpose picker, the
annotations or the reference panel when the editor is not open.

#### Scenario: No regression with the editor closed

- **WHEN** the app is used with the editor never opened
- **THEN** every existing view and control behaves exactly as before
