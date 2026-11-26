# Spec Delta

> **Superseded by the `local-release` change.** The hosted pipeline this delta describes cannot run
> on this account — the runner minutes are refused, so no job ever started. A release is now built,
> checked, scanned and installed on this machine by `RealBook-App/src-tauri/scripts/release.sh`, and
> no automation builds Windows: that is a manual step on a Windows machine, stated plainly in
> `.github/AGENTS.md`.

## Purpose

Builds and publishes the desktop application for macOS and for Windows from one tag, on each
platform's own machine, because neither the Python freezer nor the desktop bundler can
cross-compile.

## ADDED Requirements

### Requirement: Each platform is built on its own machine from one tag

The release pipeline SHALL build the macOS installers on a macOS runner and the Windows installers on
a Windows runner, from a single version tag and a single set of sources, and SHALL NOT attempt to
cross-compile either the sidecar or the desktop bundle.

#### Scenario: A version tag is pushed

- **WHEN** a tag matching `v*` is pushed
- **THEN** the pipeline builds the macOS installers on macOS and the Windows installers on Windows
  from that same tag

#### Scenario: The two builds come from the same sources

- **WHEN** either platform's build starts
- **THEN** it checks out the tagged commit, so the macOS and the Windows installers describe the same
  source revision

### Requirement: The sidecar is named for the platform Tauri bundles on

The sidecar SHALL be written to `src-tauri/binaries/` as `realbook-server-<target-triple>`, with a
`.exe` extension on Windows, where `<target-triple>` is the host triple reported by the Rust
toolchain in use.

#### Scenario: Freezing on Windows

- **WHEN** the sidecar is frozen on a 64-bit Windows host
- **THEN** the Tauri bundle input is `binaries/realbook-server-x86_64-pc-windows-msvc.exe`

#### Scenario: Freezing on macOS

- **WHEN** the sidecar is frozen on Apple Silicon
- **THEN** the Tauri bundle input is `binaries/realbook-server-aarch64-apple-darwin`, unchanged

### Requirement: One installer set per platform

Each platform's build SHALL produce the same two kinds of installer: an application and a disk image
on macOS, and a Microsoft Installer and an NSIS setup executable on Windows. Every build SHALL upload
both of its installers as a workflow artifact, and a tagged build SHALL attach them to the release.

#### Scenario: Collecting the macOS installers

- **WHEN** the macOS build finishes
- **THEN** `RealBook Navigator.app` and a `.dmg` are produced, both are uploaded as the macOS build
  artifact, and on a tag the `.dmg` is attached to the release (a release asset must be a single
  file, and the `.app` travels inside the disk image)

#### Scenario: Collecting the Windows installers

- **WHEN** the Windows build finishes
- **THEN** a `.msi` and a NSIS `-setup.exe` are produced, both are uploaded as the Windows build
  artifact, and on a tag both are attached to the release

#### Scenario: An expected installer was not produced

- **WHEN** the build finishes without one of its two installers
- **THEN** the release step fails rather than publishing an incomplete installer set

### Requirement: The build recipe does not depend on a checkout location

The build scripts SHALL locate the repository from their own file location and SHALL NOT contain an
absolute path to any one developer's checkout, so that the same recipe runs unchanged on a
developer's machine and on a CI runner.

#### Scenario: Running from a different directory

- **WHEN** the repository is checked out at a path other than the one the scripts were written on
- **THEN** the scripts find the application, the library root and their own output directories
  without any path being edited by hand

#### Scenario: Running on the macOS checkout

- **WHEN** the scripts run on the checkout they were written on
- **THEN** they resolve to exactly the same application path and library root as before the change

### Requirement: Publication is gated on the secret scan

The pipeline SHALL scan each built bundle for the live API key values before publishing it, SHALL
fail the release when a key is found, and SHALL refuse to report a pass when it could not read any
key value to search for.

#### Scenario: A key is present in the bundle

- **WHEN** a live key value is found anywhere in the built bundle
- **THEN** the release fails and the offending file names are reported, without the key being printed

#### Scenario: No key value is available to search for

- **WHEN** the scan cannot read any key value on the machine it runs on
- **THEN** it aborts with a clear message instead of reporting that the bundle is clean

### Requirement: The macOS build is not regressed

The change SHALL leave the macOS build path working exactly as before: the same script entry point,
the same bundle targets, and the same output artifacts.

#### Scenario: Building macOS after this change

- **WHEN** the macOS recipe is run after this change
- **THEN** it produces the same `.app` and `.dmg` it produced before, with the same bundle targets and
  no new manual step
