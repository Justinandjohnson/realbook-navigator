# Spec Delta

## Purpose

Ships the app as a real desktop application for macOS and Windows, carrying the books so the player
does not have to keep a separate folder in place.

## ADDED Requirements

### Requirement: One codebase, two desktop platforms

The system SHALL be built as a desktop application for macOS and for Windows from a single codebase,
and the packaged application SHALL serve the same interface and the same practice features as the
browser version.

#### Scenario: Installing on each platform

- **WHEN** the player installs the macOS build and, separately, the Windows build
- **THEN** each runs as its own application and shows the same RealBook Navigator interface

#### Scenario: Working offline

- **WHEN** the player uses the application with no network connection after its books are in place
- **THEN** charts, search, practice features and annotations all still work, apart from the
  features that inherently need the network (the voice model and machine reading)

### Requirement: Books come with the app

The application SHALL make the books available without the player arranging a folder, by importing
them into the application's own data location on first run, and SHALL make this import resumable so
an interrupted import does not have to start over.

#### Scenario: First run

- **WHEN** the application is started for the first time with the book source available
- **THEN** it imports the books into its own data location and reports how far along it is

#### Scenario: Updating the app

- **WHEN** the application is updated to a newer version
- **THEN** previously imported books and the player's annotations, practice log and audio are still
  present and are not re-imported

### Requirement: No secrets in the shipped application

The shipped application MUST NOT contain the OpenAI or OpenRouter credentials. Any credential needed
at runtime SHALL be supplied by the player and stored outside the application bundle.

#### Scenario: Inspecting a release build

- **WHEN** a release build is searched for the API keys
- **THEN** they are absent from the application and its bundled resources

### Requirement: iOS is out of scope for this change

The mobile build SHALL NOT be part of this change; the desktop builds are delivered first and iOS is
planned separately.

#### Scenario: Asking for the phone app

- **WHEN** the phone application is requested while this change is in force
- **THEN** it is handled as separate later work, not as part of this delivery
