# Spec Delta

## Purpose

One button, and the analysis is about the music on screen.

## ADDED Requirements

### Requirement: One red button records and stops

The app SHALL offer a single record control, reachable from any screen, that
starts recording on one press and stops on the next, and SHALL NOT require a
drill, a count-in or a menu.

#### Scenario: Two presses make a take
- **WHEN** the player presses the record control and presses it again
- **THEN** one finished take exists with the audio stored locally

### Requirement: The take carries the tune being practised

A take recorded while a chart is open SHALL carry that tune, its book and page,
the player's written key and the tempo, and SHALL carry the bars being looped
when a loop is set.

#### Scenario: A take knows its tune
- **WHEN** a take is recorded with a tune open
- **THEN** the stored take names that tune and page, and the judgment is made
  against that tune's changes

#### Scenario: A loop narrows the focus
- **WHEN** a loop is set while recording
- **THEN** the bars of that loop are given to the judge as the place to keep its
  advice

### Requirement: Without a tune it says what it can do

A take recorded with no chart open SHALL still be heard and described, and the
result SHALL state plainly that it could not be compared with a tune.

#### Scenario: No tune open
- **WHEN** a take is recorded with nothing open
- **THEN** the verdict is shown and the app says the playing was not compared
  with a tune's changes
