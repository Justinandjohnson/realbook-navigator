# Spec Delta — `band-synth`

## Purpose

Render the arranged MIDI to a WAV **offline in the browser** through a single vendored,
permissively licensed SoundFont synthesizer, so the band becomes a file the existing
player can play — with no second transport and no vendor content.

## ADDED Requirements

### Requirement: The arrangement is rendered offline to a WAV

The band track SHALL be rendered **offline** — not by a second transport and not by
re-recording the speakers — from the arranged MIDI to a WAV, and the WAV SHALL be the
artefact that is uploaded to the band slot.

#### Scenario: A rendered WAV is produced

- **WHEN** the arranged MIDI is rendered
- **THEN** the output is a RIFF/WAVE buffer at the synthesizer's sample rate whose audio
  is not silent

#### Scenario: Rendering does not play audio

- **WHEN** the render runs
- **THEN** it is an offline render to a buffer; it does not depend on a live transport and
  does not sound through the player while it runs

### Requirement: One synthesizer and one bank, both pinned

The synthesizer SHALL be `spessasynth_core` at a pinned version, and the bank SHALL be a
permissively licensed SoundFont at a pinned version with a recorded checksum. Both
licences SHALL be recorded beside the vendored files. There MUST be a single synth and a
single bank — no fallback synth and no second bank.

#### Scenario: The vendored synth reports its version and licence

- **WHEN** the vendored synth's provenance is read
- **THEN** it names the exact library version and its licence, and the exact bank version,
  its licence and its checksum

#### Scenario: No second synth is attempted

- **WHEN** a band track is rendered
- **THEN** only the one vendored synthesizer is used

### Requirement: The app stays a no-build SPA

The synthesizer SHALL be loaded from `static/vendor/` as a pre-built module. The app MUST
NOT gain a build step, a bundler run at deploy time, or a CDN dependency.

#### Scenario: The app loads with no build

- **WHEN** the served app is opened
- **THEN** it loads the vendored synth from a local path and needs no build command to run

### Requirement: No vendor content ships

The build MUST NOT contain iReal's SoundFont, their style data, their Real Drums audio,
their fonts or their branding. Only permissively licensed pieces (the synth and a freely
licensed bank) and our own style content SHALL be present.

#### Scenario: The vendor folder ships clean

- **WHEN** `static/vendor/` is inspected
- **THEN** it holds only the permissively licensed synth, its licence, the freely licensed
  bank and its licence — no vendor SoundFont or vendor style data
