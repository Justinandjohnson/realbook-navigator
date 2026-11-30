# Spec Delta

## Purpose

The coach is the app, and the coach needs an API key. Today that key can only
arrive from a developer's environment or a file a developer drops on disk, so a
person who installs the app gets a working library and a microphone that says it
has no key. This capability makes the app find the keys already on the machine,
and gives the player somewhere in the app to paste one when it cannot.

## ADDED Requirements

### Requirement: A key already on this machine is used without pasting

The system SHALL look for its API keys in the launch agent's plist as well as in
the keys files, so a machine that already has the keys configured runs the coach
with no further setup, and SHALL prefer a key from the environment or a keys file
over one from the plist so an explicit choice always wins.

#### Scenario: The packaged app finds this Mac's keys

- **WHEN** the app starts on a machine whose launch agent carries the OpenAI and
  OpenRouter keys and no keys file exists
- **THEN** the coach and the ear work without the player pasting anything, and
  the settings screen reports both keys as present

#### Scenario: An explicit choice still wins

- **WHEN** a key is already set in the environment and the plist carries a
  different value for the same name
- **THEN** the environment's value is the one used, and the source reported is
  the environment

### Requirement: The app says where each key came from, never the key

The settings status SHALL report for each key whether it is present, how long it
is, where it came from and a masked hint, and SHALL NOT return the key itself in
any response.

#### Scenario: A present key is described, not revealed

- **WHEN** the settings status is read for a key that exists
- **THEN** the answer carries its name, whether it is present, its length, its
  source and a hint of a few leading characters and the last four, and no
  complete key value

#### Scenario: An absent key says so

- **WHEN** the settings status is read for a key that does not exist
- **THEN** the answer says it is not present, with no length and no hint

### Requirement: A pasted key is saved privately and takes effect at once

The system SHALL write a pasted key into the app's own keys file, readable only
by its owner, and SHALL make it available to the running process immediately so
the player does not have to relaunch the app.

#### Scenario: A good key is saved

- **WHEN** a key of a plausible length is saved from the settings screen
- **THEN** it is stored in the app data directory with owner-only permissions,
  the answer confirms what was saved with its source, and the voice dock can
  listen without a restart

#### Scenario: Saving does not disturb the other keys

- **WHEN** one key is saved while another is already present
- **THEN** the other key is still present, with the source it had before

### Requirement: Something that is not a key is refused plainly

The system SHALL refuse an empty value, and a value too short to be a key, with
one plain sentence naming the field and what is wrong, and SHALL NOT write it.

#### Scenario: Nothing pasted

- **WHEN** the settings screen saves with no value
- **THEN** the request is refused in one sentence saying no key was given, and no
  file is written

#### Scenario: A value far too short

- **WHEN** a three-character value is saved as a key
- **THEN** the request is refused in one sentence naming the field and its
  length, and the keys file is unchanged

### Requirement: The settings screen is reachable from anywhere in the app

The app SHALL offer a settings control in its top bar, visible on every tab and
whether or not a chart is open, which opens a full-screen settings surface that
closes on its own button and on Escape.

#### Scenario: Settings with no chart open

- **WHEN** the app is showing the search tab and nothing is open
- **THEN** the settings control is visible and opens the settings surface

#### Scenario: Settings closes

- **WHEN** Escape is pressed or the close control is used
- **THEN** the settings surface is gone and the page behind it is unchanged

### Requirement: The app opens at full size

The installed application SHALL open its window maximised, with a minimum size
large enough for the chart and its panes, rather than at a modest fixed size.

#### Scenario: First launch is full size

- **WHEN** the installed app is opened
- **THEN** the window is maximised and is at least the declared minimum size
