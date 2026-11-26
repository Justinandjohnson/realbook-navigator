# Spec Delta

## Purpose

Lets the player mark up a chart — highlight the bars that matter and leave notes — and have those
marks come back with the page.

## ADDED Requirements

### Requirement: Highlight bars on a chart

The system SHALL let the player highlight bars on a chart page, and SHALL save those highlights
against that tune and page so they appear again when the page is opened.

#### Scenario: Highlighting and returning

- **WHEN** the player highlights bars 5 to 8 on a chart page, closes the chart and opens it again
- **THEN** bars 5 to 8 are still highlighted

#### Scenario: Removing a highlight

- **WHEN** the player removes a highlight
- **THEN** it disappears and stays gone on reopening

### Requirement: Notes on a chart

The system SHALL let the player attach a written note to a chart page, save it against that tune and
page, show it when the page is opened, and allow it to be edited and deleted.

#### Scenario: Adding a note

- **WHEN** the player writes a note on a chart page
- **THEN** the note is saved and shown on that page from then on

#### Scenario: Editing and deleting

- **WHEN** the player changes or deletes a note
- **THEN** the saved note matches the change

### Requirement: Annotations are local and per page

Highlights and notes SHALL be kept on the player's own machine, SHALL be kept per tune and page so
annotating one page does not mark another, and MUST NOT require an account or a network.

#### Scenario: Pages do not leak

- **WHEN** the player annotates page 40 of a tune and opens page 41
- **THEN** page 41 shows no annotations from page 40

#### Scenario: Kept across restarts

- **WHEN** the app is closed and reopened
- **THEN** all highlights and notes are still present
