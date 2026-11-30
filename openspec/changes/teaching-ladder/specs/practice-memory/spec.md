# practice-memory

## ADDED Requirements

### Requirement: What has been played is readable
The coach SHALL be able to answer what the player has played from the app's own
records: every take the app recorded (tune, when, notes heard, judged or not), every
drill result, and every practice day the player logged. The answer SHALL be assembled
from those sources, not from the conversation.

#### Scenario: the player asks what they played recently
- **WHEN** the coach reads `practice_log` while takes exist on disk
- **THEN** the result lists those tunes with when they were played and how many notes were heard

### Requirement: What has not been played is named
The same read SHALL name what the player has never touched: essentials with no take, no
drill and no logged day. An empty list SHALL say plainly that nothing is outstanding
rather than being omitted.

#### Scenario: a tune never played
- **WHEN** a tune appears in no take, no drill and no logged day
- **THEN** it is listed as not yet played

### Requirement: One read merges every source
Takes live as files on the server and practice days live in the page's store, so the
read SHALL come from both and SHALL NOT fail when one is empty.

#### Scenario: no practice day has been logged by hand
- **WHEN** the browser store holds no practice day but takes exist
- **THEN** the takes still appear and the streak reads zero
