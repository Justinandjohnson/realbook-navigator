# Spec Delta — `drills`

## Purpose

Let the app teach by itself. A drill shows what to play, counts in, records a fixed
number of bars, transcribes the take, grades it and repeats hands-free until it passes.
A lesson is a list of drills and explanation cards. The player, the voice coach or
Claude can start one; the app runs it.

## ADDED Requirements

### Requirement: A drill shows what to play

A drill SHALL show its `example` (written notes) as notation, with chord names above
it, and SHALL offer to play it at sounding pitch for the active instrument.

#### Scenario: A drill with an example opens

- **WHEN** `run_drill` is called with an example of E5 then D#5
- **THEN** the drill panel shows those notes on a treble staff with "Hear it"

### Requirement: Every try is recorded, transcribed and graded

After the player presses Start once, each try SHALL:

- count in;
- record exactly `bars` bars at `tempo`;
- transcribe through the existing solo transcriber;
- grade the written notes against `targets` (note, bar, beat, tolerance), `end_on`,
  `only` and `min_notes`.

Each check SHALL show a tick or a cross and say what was heard.

#### Scenario: The right notes on time

- **WHEN** the take has E5 on bar 1, beat 1 and D#5 on bar 2, beat 1
- **THEN** both checks pass and the take counts toward the streak

#### Scenario: The wrong note

- **WHEN** the take stays on E5 in bar 2
- **THEN** the D# check fails and says "heard E5 there"

### Requirement: Hands-free repetition

Tries SHALL repeat after `rest` seconds until `pass_streak` passes in a row or
`max_tries`. A lesson SHALL then move to its next step.

#### Scenario: Repeating until it is right

- **WHEN** a drill sets a pass streak of 3 and the first try fails
- **THEN** the app waits out the rest and starts the next try on its own, with no tap

#### Scenario: A lesson moves on

- **WHEN** a drill in a lesson reaches its pass streak
- **THEN** the lesson starts its next step without the player doing anything

### Requirement: Results are logged

Each finished step SHALL be appended to `/api/drill/log` (JSON lines, last 5000).
`GET /api/drill/log` SHALL return the results with counts of drills and passes.

#### Scenario: Reading progress

- **WHEN** a drill finishes
- **THEN** `GET /api/drill/log` includes it with `passed`, `tries` and the last checks
