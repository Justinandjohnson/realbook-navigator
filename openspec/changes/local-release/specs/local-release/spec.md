# Spec Delta

## Purpose

How a release of this application is produced: on this machine, by one script, with no hosted
runner, no spend, and no secret in the artifact. It replaces the tag-triggered hosted pipeline,
which could not start on this account.

## ADDED Requirements

### Requirement: A release is built and published from this machine, by one script

The repository SHALL provide exactly one method for producing a release —
`RealBook-App/src-tauri/scripts/release.sh` — and SHALL NOT require a hosted build runner for any
part of it.

#### Scenario: A release is built

- **WHEN** the release script is run on the development machine
- **THEN** it builds the whole release on that machine, using the same scripts that produced the
  previous releases, and needs no hosted service

#### Scenario: No hosted runner is required

- **WHEN** the repository is inspected for a build definition that requires hosted runner minutes
- **THEN** none is present

### Requirement: The script refuses to build a release that is not known good

The release script SHALL refuse, before building anything, unless the application's test suite prints
`ALL PASS` and every OpenSpec change passes `openspec validate <change> --strict`. A refusal SHALL
name which gate failed.

#### Scenario: A test fails

- **WHEN** the test suite does not print `ALL PASS`
- **THEN** the script stops before building, and says so

#### Scenario: A change does not validate

- **WHEN** any OpenSpec change fails strict validation
- **THEN** the script stops before building, and names the change

### Requirement: The script builds every artifact and installs it

The release script SHALL build the sidecar when the platform's binary is absent, build the
application and the disk image, scan the built bundle for secrets, and install the application into
`/Applications`. It SHALL stop the release if the scan finds a live key or a token.

#### Scenario: The sidecar is already built and current

- **WHEN** the platform's sidecar binary is present and no newer than anything it freezes
- **THEN** it is reused rather than rebuilt, so a release does not redo work that is already done

#### Scenario: The sidecar is out of date

- **WHEN** any of the sources the sidecar freezes — the server, the static directory, the packages, the
  fingerings, the build script — is newer than the sidecar binary
- **THEN** the sidecar is rebuilt, so a release never ships the previous release's code inside it

#### Scenario: The scan finds a key

- **WHEN** the built bundle carries a live key value or a `sk-` token
- **THEN** the release stops and the bundle is not installed

#### Scenario: The scan is clean

- **WHEN** the built bundle carries no live key, no `sk-` token and no `keys.json`/`.env`
- **THEN** the application is installed into `/Applications`

### Requirement: Publishing is printed, never performed silently

The release script SHALL print the exact commands that push the commit and push the version tag, and
SHALL NOT push or tag the repository itself.

#### Scenario: The build and install succeed

- **WHEN** the script reaches the end
- **THEN** it prints the push and tag commands for the owner to run, and the repository is left
  unpushed and untagged by the script

### Requirement: Secrets are never part of a release

The scan SHALL read the live key values at run time from the launch agent that already holds them,
into a file that is never printed and is removed when the script exits, and SHALL abort when it
cannot read those values rather than reporting a meaningless pass.

#### Scenario: The live values cannot be read

- **WHEN** the launch agent's values are unavailable to the scan
- **THEN** the scan exits with an error instead of reporting a clean result

#### Scenario: A scan is run over a bundle

- **WHEN** the scan inspects the application, its sidecar and the build tree
- **THEN** it reports the counts of live-key matches, token matches and secret filenames, and no key
  value is ever written to the output

### Requirement: The repository's guidance describes the loop that works here

`.github/AGENTS.md` SHALL describe the local loop — a report becomes an issue, the issue is handed to
a local agent session, the agent opens a pull request, the owner reviews and approves — and SHALL NOT
require a hosted secret or a hosted-repository setting to switch it on.

#### Scenario: The loop is read

- **WHEN** a maintainer reads the guidance
- **THEN** it names the local agent session the issue is handed to, and needs no hosted workflow, no
  repository secret and no permission setting

### Requirement: What is not built is stated plainly

Because no hosted runner builds Windows, the released artifacts SHALL be macOS only, and the guidance
SHALL say that a Windows build is a manual step on a Windows machine until it is done.

#### Scenario: The artifacts of a release are listed

- **WHEN** a release is published
- **THEN** it carries the macOS application and disk image, and states plainly that it carries no
  Windows installer
