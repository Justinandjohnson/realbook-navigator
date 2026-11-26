# Spec Delta

## Purpose

Extends the voice coach so it can drive the practice features — playing, looping, tempo,
transposition, the metronome, the tuner, the tracker and annotations — by voice, under the same
honesty rules as the rest of the coach.

## ADDED Requirements

### Requirement: Coach tools for the practice features

The coach SHALL be able to play or pause the tune, set the playback speed, set and clear an A→B
loop, turn chart synchronisation on and off, transpose the changes, start and stop the metronome,
start and stop the tuner, log practice, read the tracker, and read and add annotations. Each tool
SHALL be declared in the server's tool list and implemented in the client, and the two lists MUST
agree.

#### Scenario: Looping by voice

- **WHEN** the player says to loop bars 3 to 7
- **THEN** the coach sets that loop and confirms it in bars

#### Scenario: Slowing it down by voice

- **WHEN** the player asks the coach to slow it down
- **THEN** the playback speed is lowered without changing pitch

#### Scenario: Transposing by voice

- **WHEN** the player asks the coach to put the tune in another key
- **THEN** the coach shows the changes in that key, spelled for the player's instrument

### Requirement: The coach does not invent state

A coach tool that reports on audio or practice state SHALL report only what is really true, and when
the action cannot be carried out — for example there is no audio attached — the coach SHALL say so
plainly rather than claim success.

#### Scenario: No audio to play

- **WHEN** the player asks the coach to play a tune that has no attached audio
- **THEN** the coach says no recording is attached and offers to add one

#### Scenario: Unimplemented tool

- **WHEN** a tool is declared but not implemented in the client
- **THEN** the mismatch is treated as a defect to fix, because a declared-but-missing tool fails
  silently in voice

### Requirement: The coach still grounds book facts

Everything the coach already guarantees SHALL continue to hold: a fact about a book comes only from
the library search, page read, contents search or notation read, each stamped with its book and
page, and the coach never paraphrases a book from memory.

#### Scenario: Quoting a book alongside a practice action

- **WHEN** the coach both starts a loop and explains something from a book
- **THEN** the explanation is still tied to a book and page it actually read
