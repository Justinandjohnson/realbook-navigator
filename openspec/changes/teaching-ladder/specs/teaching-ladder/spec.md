# teaching-ladder

## ADDED Requirements

### Requirement: A term or concept has a stage
Every term and concept the coach explains SHALL carry a stage: 1 the player has never
met it, 2 it has been introduced, 3 the player has demonstrated it. A term SHALL start
at stage 1 and SHALL be stored on the server so every session reads the same ladder.

#### Scenario: a term is asked about for the first time
- **WHEN** the store is asked about a term it has never seen
- **THEN** it answers stage 1, without an error

### Requirement: Only demonstrated understanding advances a stage
Explaining a term SHALL move it to stage 2. Only a demonstrated understanding - the
player plays it back - SHALL move it to stage 3. No other event, including the player
saying "ok" or "got it", SHALL advance a stage.

#### Scenario: a new term is explained
- **WHEN** the coach calls `explain` with `terms` naming a term at stage 1
- **THEN** the term is stored at stage 2 and the result reports its stage

#### Scenario: the player demonstrates it
- **WHEN** the coach calls `explain` with `understood` naming that term
- **THEN** the term is stored at stage 3 and the result lists it in `now_known`

### Requirement: The wording follows the stage
At stage 1 the term SHALL NOT be used, and a comparison SHALL come first. At stage 2
the term MAY be used and SHALL be defined in the same breath in six words or fewer. At
stage 3 the term SHALL be used plainly with no definition. The instructions SHALL state
this ladder and SHALL require the coach to read a term's stage before defining it again
or assuming it.

#### Scenario: a concept already demonstrated
- **WHEN** a concept is at stage 3 and the player asks to go deeper
- **THEN** the answer starts above the definition, not at it

### Requirement: One read answers what the player knows
`practice_log` SHALL return the terms and concepts with their stages, so the coach can
choose its wording without a second action and without inventing a stage.

#### Scenario: the coach checks its footing before teaching
- **WHEN** the coach reads `practice_log`
- **THEN** the result lists the known terms with their stages and the concepts with theirs
