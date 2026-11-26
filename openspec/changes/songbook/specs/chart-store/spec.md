# Spec Delta — `chart-store`

## Purpose

Keep the player's own imported and edited charts somewhere safe — a place the
app's own first-run import will never rewrite — and move charts in and out through
the `irealb://` codec.

## ADDED Requirements

### Requirement: User charts live in the app data directory

The app SHALL store user charts under the resolved app data directory, one chart
per file, addressed by an id that cannot leave that folder. User charts MUST NOT be
stored under the scanned-library tree, because the first-run import rewrites files
there and compares sizes.

#### Scenario: A hostile id cannot escape

- **WHEN** a chart is requested, saved or deleted with an id that tries to climb
  out of the chart folder
- **THEN** the request is refused plainly and no file outside the folder is
  read, written or removed

#### Scenario: A user chart survives a re-import

- **WHEN** the first-run book import runs again over a populated data directory
- **THEN** every user chart is still present and byte-identical

### Requirement: Import and export through the codec

The app SHALL import a chart from an `irealb://` string or payload and SHALL export
a stored chart back to `irealb://`. Importing the same chart twice SHALL replace it
rather than create a duplicate.

#### Scenario: Import then export

- **WHEN** a chart is imported and then exported
- **THEN** the exported `irealb://` decodes to the same tune, key and form that was
  imported

#### Scenario: Importing twice

- **WHEN** the same chart is imported a second time
- **THEN** the store still holds one chart for it, not two

### Requirement: The chart list is honest

Listing charts SHALL report what is actually stored, and a chart that is not stored
SHALL be reported as missing rather than returned as an empty chart.

#### Scenario: A missing chart

- **WHEN** a chart id that is not stored is requested
- **THEN** the app says plainly that the chart is missing
