## ADDED Requirements

### Requirement: Learner continuity
RealBook SHALL let a learner select a specific instrument and save and retrieve the current lesson checkpoint for that instrument across app restarts.

#### Scenario: Returning learner resumes a lesson
- **WHEN** a learner saves a checkpoint and reopens the app
- **THEN** the Coach tab offers to resume with the same instrument, curriculum level and next practice step

#### Scenario: Different instruments retain independent progress
- **WHEN** a learner changes instruments and later selects the original instrument
- **THEN** RealBook restores the original instrument's saved checkpoint

### Requirement: Instrument-aware coaching
A lesson turn SHALL give the live coach access to the selected instrument, saved checkpoint, practice resources and app controls.

#### Scenario: Learner begins with one action
- **WHEN** a learner selects an instrument and starts or resumes a lesson
- **THEN** the coach receives the instrument and checkpoint and can use the existing lookup and display tools to guide the next exercise

#### Scenario: Learner asks for performance feedback
- **WHEN** a learner asks the coach to assess playing
- **THEN** the coach grounds its assessment in available tuner or recorded-take data and states when it lacks a usable recording

### Requirement: Chart evidence in lessons
The coach SHALL distinguish the open chart's edition and printed page from a machine read of a different edition. It SHALL avoid presenting a conflicting or unmatched result as an exact reading of the open page.

#### Scenario: Cross-edition page collision
- **WHEN** a player asks about printed bars and the page number points to a different tune in the machine-read edition
- **THEN** the coach uses a matching source if available and states what it could not verify from the printed bars

### Requirement: Live feedback and saved performance evidence
During a player-started drill the app SHALL show sufficiently confident pitch measurements as they arrive and save the attempt's measured feedback with its recorded take. The coach SHALL identify the measured feedback as provisional until it reviews the finished attempt.

#### Scenario: Learner plays a targeted note
- **WHEN** confident pitch matches an explicit drill target inside its time window
- **THEN** the app acknowledges the target during recording and the saved take includes that observation

#### Scenario: Learner revisits a recorded attempt
- **WHEN** the learner reviews a completed attempt after capture
- **THEN** the saved take links its audio, measured feedback and available post-take analysis
