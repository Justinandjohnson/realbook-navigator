# own-keys

## ADDED Requirements

### Requirement: A key a visitor saves is theirs alone

A key saved from the settings screen SHALL be written into the folder of the person who
saved it, and a save by one person SHALL NOT change the key any other person's requests
use.

#### Scenario: A visitor saves a key and the owner keeps theirs

- **WHEN** a visitor (a signed id from the tunnel) saves an OpenAI key
- **THEN** the key is written under that visitor's folder
- **AND** the owner's key file and the process environment are unchanged
- **AND** the owner's next realtime session still uses the owner's key

#### Scenario: The owner's save still works exactly as before

- **WHEN** this machine saves a key through the same screen
- **THEN** it is written to the root key file and the process picks it up

### Requirement: Work is spent on the key of the person asking

Every place a key is used SHALL resolve it for the request that needs it: the visitor's own
key when they have one, otherwise the instance's key.

#### Scenario: A visitor with a key does not spend the owner's credit

- **WHEN** a visitor with their own key asks for a realtime session or a take judgement
- **THEN** the outbound call carries the visitor's key
- **AND** the owner's key is never sent for that request

#### Scenario: A visitor with no key behaves like today

- **WHEN** a visitor has saved nothing
- **THEN** the instance key is used, so the app keeps working for them

### Requirement: The report never reveals a key

The settings report SHALL return only a mask and a source for the asking person, and SHALL
NOT include any key material belonging to someone else.

#### Scenario: A visitor cannot read the owner's key

- **WHEN** a visitor opens the settings report
- **THEN** each entry is masked
- **AND** no entry carries a value that came from another person's file or the environment
- **AND** the source says the key is theirs

#### Scenario: An unreadable own file falls back quietly

- **WHEN** a visitor's key file is missing or malformed
- **THEN** the report and the requests fall back to the instance key without an error
