# Spec Delta — `irealb-codec`

## Purpose

Read and write the `irealb://` chart format so charts can be imported, exported
and used as a bar-gridded model, without depending on any vendor content.

## ADDED Requirements

### Requirement: Decode a chart to a bar-gridded model

The codec SHALL decode an `irealb://` URL — and the bare payload form the share
sheet produces — into a chart model carrying the title, composer, style, key,
minor flag, time signature, sections and a list of bars, each bar carrying its
chord cells and its repeat/ending/final markings.

#### Scenario: A real chart decodes

- **WHEN** a chart produced by the vendor app is decoded
- **THEN** the result fills the title, key, style, time signature, sections and
  bars, and every bar's chord cells are present in order

#### Scenario: The bare payload form decodes

- **WHEN** the codec is given the payload without the `irealb://` scheme
- **THEN** it decodes to the same model as the full URL form

### Requirement: Encode a chart back to the format

The codec SHALL encode a chart model to a valid `irealb://` URL using the same
field order and the same obfuscation the format uses, and a chart the codec
authored SHALL round trip losslessly.

#### Scenario: Lossless round trip

- **WHEN** a chart is encoded and the result decoded again
- **THEN** the two models are equal field by field, including every bar and cell

#### Scenario: Another reader accepts the output

- **WHEN** an encoded chart is given to an independent reader
- **THEN** it imports as the same tune, key and form

### Requirement: Malformed input is refused plainly

The codec MUST NOT raise a traceback to a caller and MUST NOT silently invent a
chart. A payload that is not a chart, is truncated, or carries a sentinel that
does not match SHALL fail with a plain message naming what was wrong. A chart with
a chord token the codec does not recognise MAY decode with that cell marked as
unclear rather than failing the whole chart, and the marking SHALL be visible in
the model.

#### Scenario: Garbage is refused

- **WHEN** the codec is given a non-chart string or a truncated payload
- **THEN** it fails with a plain message, and no partial chart is returned as if
  it were complete

#### Scenario: An unknown chord degrades visibly

- **WHEN** a chart contains a chord token the codec does not recognise
- **THEN** the chart still decodes and that cell is marked unclear in the model

### Requirement: No vendor content is required or shipped

The codec SHALL work from the format alone. It MUST NOT embed, ship or require any
vendor chart file, playlist, SoundFont, style data or branding. Charts used to
prove the codec SHALL be held as test data only and SHALL NOT be shipped.

#### Scenario: The codec ships clean

- **WHEN** the release build is scanned
- **THEN** no vendor chart file, playlist or branding asset is present in it
