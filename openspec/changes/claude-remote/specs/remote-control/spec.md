# Spec Delta — `remote-control`

## Purpose

Let a local agent use the voice coach's fixed menu of actions on the page the player has
open, so lessons can be set up and practice read and logged. No new actions are added.

## ADDED Requirements

### Requirement: Only the coach's own actions can be sent

`POST /api/remote/command` SHALL accept a `tool` only if it is a name in `COACH_TOOLS`,
and `args` only if it is a JSON object. Otherwise it SHALL refuse with HTTP 400 and SHALL
send nothing to any page.

#### Scenario: An unknown tool is refused

- **WHEN** a command names a tool that is not in `COACH_TOOLS`
- **THEN** the answer is HTTP 400 and no page receives anything

### Requirement: Writes need the remote header

`POST /api/remote/command` SHALL refuse a request without the header
`X-RealBook-Remote: 1` with HTTP 403.

#### Scenario: A request without the header

- **WHEN** a command arrives without `X-RealBook-Remote: 1`
- **THEN** the answer is HTTP 403

### Requirement: Exactly one window acts

Each command SHALL go to exactly one open page: the visible page focused most recently.

#### Scenario: Two windows are open

- **WHEN** two pages are open and the player last focused page A
- **THEN** a command reaches page A only

#### Scenario: The player switches windows

- **WHEN** the player focuses page B
- **THEN** the next command reaches page B only

### Requirement: The answer is the page's own

The page SHALL run each command through `window.Coach.act` and post its return value
back. The command endpoint SHALL return that value as `result`.

#### Scenario: The page runs a command

- **WHEN** a command `set_loop` is sent with `{"from": 29, "to": 44}`
- **THEN** the endpoint returns `{"ok": true, "tool": "set_loop", "result": <what Coach.act returned>}`

### Requirement: Nothing waits forever

With no page open, a command SHALL fail with HTTP 409 and a plain message saying to open
the app. When the page does not answer within the timeout (1–60 s, default 20 s), it
SHALL fail with HTTP 504.

#### Scenario: The app isn't open

- **WHEN** a command is sent and no page is connected
- **THEN** the answer is HTTP 409 saying to open the app

### Requirement: The player sees what was done

The page SHALL show a short notice naming each action it runs for the agent, except
`read_screen`.

#### Scenario: An action is run

- **WHEN** the agent runs `metronome`
- **THEN** the page shows "Claude: metronome"
