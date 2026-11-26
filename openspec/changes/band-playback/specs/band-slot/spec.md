# Spec Delta — `band-slot`

## Purpose

Keep a rendered band track in its own route namespace and its own directory, so the
player's own recording for a tune is never overwritten, and carry the computed bar map
with the track so the existing transport can name bars.

## ADDED Requirements

### Requirement: The band track lives in its own namespace

Band tracks SHALL be stored and served under a namespace separate from the player's own
recordings (`/api/band/...` versus `/api/audio/...`) and in their own directory. No band
write MUST create, modify or delete any file under the player's recording directory, and
`/api/audio/{tune}` MUST keep reporting the player's recording untouched.

#### Scenario: The player's recording is untouched

- **WHEN** the player has a recording for a tune and a band track is then written for the
  same tune
- **THEN** the recording file is byte-identical to before, and `/api/audio/{tune}` still
  reports it present with its original size

#### Scenario: A band track is served on its own route

- **WHEN** a band track exists for a tune
- **THEN** it is fetched from the band route's file endpoint with byte ranges, and the
  audio route is not used for it

### Requirement: The band routes

The app SHALL expose: a route that arranges a grid into MIDI and returns it with the
computed bar map; a route that stores a rendered WAV for a tune together with the bar map
it was rendered from; a route that reports whether a band track exists and what it is; a
route that serves the band track's file with byte ranges; a route that deletes it; and a
route that lists the styles.

#### Scenario: A rendered track is stored and read back

- **WHEN** a rendered WAV and its bar map are posted for a tune
- **THEN** the detail route reports it present with its size, and the file route returns
  the same bytes

#### Scenario: Writing replaces, not duplicates

- **WHEN** a band track is posted twice for the same tune
- **THEN** exactly one track file remains for that tune, the latest

### Requirement: The bar map rides with the track

The stored band track SHALL carry the computed bar map with it, so the app can write that
map into the existing bar-map store and the transport can name and loop bars without
anyone tapping them.

#### Scenario: The stored track carries its map

- **WHEN** a band track is stored
- **THEN** reading it back yields the same number of bars and start times as the map the
  engine computed

### Requirement: The slot refuses hostile input plainly

A hostile tune key (one that could climb out of the band directory), an empty upload, or
an upload larger than the band limit MUST be refused with a plain message and no file
written. A band track MUST NOT be readable under a name other than the tune key it was
stored with.

#### Scenario: A climbing tune key is refused

- **WHEN** a band track is posted under a tune key such as `../../x`
- **THEN** it is refused, and no file is created outside the band directory

#### Scenario: An oversize upload is refused

- **WHEN** a band upload exceeds the limit
- **THEN** it is refused as too large and nothing is stored
