# Spec Delta

## Purpose

Keeps a local record of what the player has practised and turns it into a streak and a daily
suggestion.

## ADDED Requirements

### Requirement: Record practice

The system SHALL record a practice entry for a tune, naming the tune and the day, and SHALL keep
that log on the player's own machine without requiring any account or network.

#### Scenario: Logging a practice session

- **WHEN** the player finishes working on a tune and logs it
- **THEN** the system records the tune and the day, and the practice log shows the entry

#### Scenario: Surviving a restart

- **WHEN** the app is closed and reopened
- **THEN** the practice log is still there

### Requirement: Streak

The system SHALL show how many days in a row the player has practised, counting a day as practised
when at least one entry exists for it.

#### Scenario: Consecutive days

- **WHEN** the player has practised on each of the last four days including today
- **THEN** the system shows a streak of four days

#### Scenario: A missed day

- **WHEN** the player last practised three days ago
- **THEN** the system shows the streak as broken rather than as a longer run that includes the gap

### Requirement: What should I play today

The system SHALL suggest what to play, drawing on the practice log together with the app's existing
jam-essentials and learning-path content, and SHALL explain briefly why each suggestion is made.

#### Scenario: A suggestion with a reason

- **WHEN** the player asks what to play today
- **THEN** the system offers one or more tunes or exercises with a short reason for each

#### Scenario: First use

- **WHEN** the player asks what to play today with no practice history
- **THEN** the system suggests starting points that suit a new log rather than showing nothing
