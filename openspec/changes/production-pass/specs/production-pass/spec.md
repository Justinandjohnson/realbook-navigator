## ADDED Requirements

### Requirement: A name from the request is checked before it is a path

The server SHALL reject a book that is not on the shelf before any path is built
from it, so a query string can never select a file outside the harmony directory.

#### Scenario: A traversal attempt is refused

- **WHEN** `GET /api/practice/plan?book=../../etc/passwd` arrives
- **THEN** the answer is a plain 404 saying no changes were read for that page,
  and no file outside the harmony directory is opened

#### Scenario: A real book still resolves

- **WHEN** `GET /api/practice/plan?book=rb1&page=56` arrives
- **THEN** the plan is built from that page's changes as before

### Requirement: The character budget counts everything that is sent

The realtime session SHALL be measured as instructions + tools + the learner brief,
both in the suite and at runtime before the body is posted, and the cap SHALL NOT
be raised to make a longer text fit.

#### Scenario: A brief with a saved checkpoint fits

- **WHEN** the learner store holds an instrument and a checkpoint
- **THEN** the measured body is at or under the budget and the session is minted

#### Scenario: A body over the cap is refused in one sentence

- **WHEN** the measured body exceeds the cap
- **THEN** the route answers 503 saying the session is over its character budget,
  naming the numbers, and nothing is posted

### Requirement: A recorded take can always be played

The player transport SHALL be visible whenever a take is on the strand, and the
music SHALL be fitted above the transport, the listen strip and the dock.

#### Scenario: The transport shows with a take

- **WHEN** a take is loaded on an open chart
- **THEN** `#ply` is displayed, and the picture's measured height clears it

#### Scenario: Nothing overlaps on a short window

- **WHEN** the window is 402x874
- **THEN** the picture, the dock and the strip do not cover one another

### Requirement: A failed read is one plain sentence, never a dead end

A search, a creator list or a store read that fails SHALL say so in one sentence
and leave the app usable; a provider body SHALL be logged, never echoed.

#### Scenario: Search fails

- **WHEN** `/api/search` returns an error or no results array
- **THEN** the results pane says the library could not be reached and offers the
  next tap, and the console has no uncaught error

#### Scenario: A store file is corrupt

- **WHEN** `coach_learner.json` or `coach_terms.json` cannot be parsed
- **THEN** the app starts that store empty instead of answering 500
