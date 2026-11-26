# Spec Delta — `bar-grid`

## Purpose

Give the app's own scanned tunes a bar/beat/section grid, computed on demand and
cached, so bars can be counted, forms looped and a grid handed to an arrangement
engine — without altering the existing machine-read harmony records.

## ADDED Requirements

### Requirement: A grid is computed on demand for a page

The app SHALL expose a route that returns a bar grid for one scanned page: the key,
the sections, and a list of bars whose cells carry the chords and their beat
positions. The grid SHALL be produced from the same vision path the app already
uses for chord reading.

#### Scenario: A page with chords grids

- **WHEN** a grid is requested for a page the app has machine-read
- **THEN** the response carries the key, the sections and a bar list whose cells
  hold the chords in the right order, and the number of bars matches the page's
  form

#### Scenario: The grid agrees with the flat record

- **WHEN** a page's grid and its existing machine-read flat chord list are compared
- **THEN** the grid's cells hold the same set of chords in the same order

### Requirement: The grid is cached without touching the harmony records

A computed grid SHALL be cached in its own file, separate from
`Library/harmony_ai/`. The existing machine-read records MUST NOT be written to by
this capability.

#### Scenario: Harmony records are untouched

- **WHEN** a grid is computed and cached
- **THEN** every file under `Library/harmony_ai/` has the same size, mtime and
  checksum as before

### Requirement: A page that cannot be gridded is refused

If a page has no machine-read chords, or the vision path cannot produce a grid for
it, the app SHALL say so plainly. It MUST NOT return an empty grid as if it were a
successful reading.

#### Scenario: No reading, no grid

- **WHEN** a grid is requested for a page with no machine-read chords
- **THEN** the app answers plainly that there is no grid for that page
