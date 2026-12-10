# solo-corpus

## ADDED Requirements

### Requirement: The corpus is fetched once and verified

The app SHALL obtain the Weimar Jazz Database from its published URL when it is
missing, SHALL verify the download before using it, and SHALL keep it out of the
repository. A download SHALL write to a temporary name and replace the database only
after the file is plausible and `solo_info` answers.

#### Scenario: A fresh install has no corpus

- **WHEN** no database exists in the app's data root
- **THEN** the status reports `available: false` and why
- **AND** no match is invented from an empty index

#### Scenario: A broken download does not replace a good copy

- **WHEN** the download is truncated or the probe query fails
- **THEN** the existing database, if any, is untouched
- **AND** the status keeps saying the corpus is unavailable

### Requirement: Matching uses the notes the app determined

The matcher SHALL build its phrases from the take's own transcription, not from the
model's description, and SHALL compare transposition-independent interval sequences of
5 to 10 notes. Every match SHALL resolve to a real row in the database.

#### Scenario: A phrase from a known solo is found

- **WHEN** a take reproduces an interval shape present in the corpus
- **THEN** the match names the performer, the tune, the bar and beat, and the chord
- **AND** says whether it is rare or common across the corpus

#### Scenario: A phrase nobody has played is not forced to match

- **WHEN** no window has a hit
- **THEN** the answer is "no match in corpus"
- **AND** no performer or tune is named

### Requirement: The judge hears the take and then uses the corpus

The take's verdict SHALL be produced with both the audio and the corpus evidence, and
the prompt SHALL forbid naming a player, tune or bar that the evidence does not name.

#### Scenario: The evidence is in the prompt

- **WHEN** a take is judged with the corpus available
- **THEN** the prompt carries the matched phrases and their rarity
- **AND** the verdict keeps its own shape (summary, strengths, one fix, bars, confidence)

#### Scenario: A missing corpus does not block hearing

- **WHEN** the corpus is unavailable
- **THEN** the take is still judged from the audio
- **AND** the prompt says the corpus was unavailable rather than leaving a blank

### Requirement: What the player sees can be traced

The take SHALL carry the matches it was judged with, and the page SHALL show them in
one readable sentence.

#### Scenario: The take card names the match

- **WHEN** a take has a rare match
- **THEN** the card says a phrase is close to that player's line and where
- **AND** a take with no match says the phrase is the shared language instead
