# Spec Delta — `chart-export`

## Purpose

Take a chart out of the app in the five forms a player actually uses: the
shareable `irealb://` URL, a MIDI file, notation as MusicXML, the rendered band
track when one exists, and a plain setlist — each a pure function of the chart
model, each correct enough to be re-read by its own reader, and each carrying no
vendor content.

## ADDED Requirements

### Requirement: The chart exports as an `irealb://` URL

The exporter SHALL encode a chart model to an `irealb://` URL in the documented
format: the fixed field list in order, the three literal substitutions, the
50-character block shuffle, the `1r34LbKcu7` sentinel and standard percent
encoding. A chart the exporter encodes SHALL decode back to the same title, key,
style, time and per-bar chords. When the documented reader for the format is
available, the exported URL SHALL be written by that reader's own writer rather
than a second one.

#### Scenario: A chart round trips through the URL

- **WHEN** a chart is exported to `irealb://` and the URL is read back
- **THEN** the title, key, style, time and every bar's chords match the chart
  that was exported

#### Scenario: The encoded bytes match the documented format

- **WHEN** a chart that the format's own reference data contains is encoded
- **THEN** the encoded music field is byte-identical to the reference encoding
  for that chart

### Requirement: The chart exports as a Standard MIDI File

The exporter SHALL write a Standard MIDI File (format 1, `MThd`) rendered from
the grid: a one-measure count-in first, then the parts, with each bar's chords
and the tune's tempo, time signature and key. The output SHALL be deterministic
for a fixed seed, so the same chart exports to the same bytes twice.

#### Scenario: A MIDI file is produced

- **WHEN** a chart is exported as MIDI
- **THEN** the bytes start with `MThd`, the header names format 1, and the track
  count is at least one, with a tempo event carrying the chart's tempo

#### Scenario: The same chart gives the same bytes

- **WHEN** the same chart is exported as MIDI twice
- **THEN** the two files are byte-identical

#### Scenario: The count-in comes first

- **WHEN** a chart is exported as MIDI
- **THEN** the first measure of the output is the count-in, and the tune's first
  bar follows it

### Requirement: The chart exports as MusicXML

The exporter SHALL write MusicXML 3.1 (`score-partwise`) for the chart — the tune
title, the key as a `fifths` value, the time signature, each bar's chord written
as a `harmony` element with a whole-note stemless note beneath it — and the
result SHALL parse as XML and SHALL render in the vendored OpenSheetMusicDisplay.

#### Scenario: MusicXML is produced and parses

- **WHEN** a chart is exported as MusicXML
- **THEN** the bytes parse as XML, the root is `score-partwise`, and every bar
  in the chart has a measure in the output

#### Scenario: The notation renders

- **WHEN** the exported MusicXML is handed to the vendored notation renderer
- **THEN** the renderer draws the chart without an error

### Requirement: The band track exports when it exists

The exporter SHALL serve the tune's rendered band track as an audio download
**when a band track for that tune is present**, with the file's own content type.
When no band track is present, the export SHALL say so plainly and MUST NOT
return an empty file, a silent stub or a computer-generated substitute.

#### Scenario: A band track is served

- **WHEN** a band track exists for the tune and its audio is requested
- **THEN** the response is that file's bytes with an audio content type

#### Scenario: No band track is refused plainly

- **WHEN** no band track exists for the tune
- **THEN** the request is refused with a plain message saying there is no band
  track for this tune, and no audio file is returned

### Requirement: The chart exports as setlist plain text

The exporter SHALL render a list of tunes to plain text, one tune per line, each
carrying its title, its key and its tempo, and its composer when the chart has
one, suitable for reading off a music stand.

#### Scenario: A setlist is produced

- **WHEN** one or more charts are exported as a setlist
- **THEN** the text has one line per chart, and each line names the tune's title,
  its key and its tempo

#### Scenario: Unicode titles survive

- **WHEN** a chart whose title contains accented or non-Latin characters is
  exported as a setlist
- **THEN** the title appears intact in the text

### Requirement: Bad input is refused plainly

An export MUST NOT raise a traceback to the caller. An empty chart SHALL be
refused or produce a documented empty-but-valid file, named as such; a chart
whose shape is wrong SHALL be refused with a plain message. No export may
silently invent music that is not in the chart.

#### Scenario: An empty chart is handled honestly

- **WHEN** a chart with no bars is exported
- **THEN** the result is either a plain refusal naming the empty chart, or a
  documented empty-but-valid file, and never a crash

#### Scenario: A malformed chart is refused

- **WHEN** an export is asked for a chart whose bars are not a list
- **THEN** it is refused with a plain message and no file is produced

### Requirement: No vendor content is shipped

The exporters SHALL work from the format and the chart model alone. They MUST NOT
embed, ship or require any vendor chart file, playlist, SoundFont, style data,
font or branding. Any vendor file used to prove an exporter SHALL be held as test
data only and SHALL NOT be shipped.

#### Scenario: The exporters ship clean

- **WHEN** the release build is scanned
- **THEN** no vendor chart file, playlist, SoundFont or branding asset is present
  in it
