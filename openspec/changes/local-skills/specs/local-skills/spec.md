# Spec Delta

## Purpose

How the checks that keep this application releasable are run from this machine: each one is a local
skill that a person or an agent can discover and load, and every skill hands the work to the script
that already does it. No hosted runner is involved and no secret is carried in a skill.

## ADDED Requirements

### Requirement: Each check is a local skill that delegates

The repository SHALL provide a project skill for each check this application needs before a release —
the test-and-validate gate, the packaged build, the secret scan, the release, and the manual Windows
build — and each skill SHALL name and invoke the repository's existing script for that check rather
than restating or reimplementing it.

#### Scenario: A skill is loaded

- **WHEN** an agent loads one of these skills by its ID
- **THEN** it receives the exact command to run, the working directory to run it from, and what a
  good result looks like

#### Scenario: A step is already scripted

- **WHEN** a skill covers a step for which the repository already has a script
- **THEN** the skill invokes that script and adds no second implementation of the step, no
  re-derived path and no second copy of the version

### Requirement: The gate is runnable and its failures are named

The checking skill SHALL run the application's test suite with the environment the launch agent
already holds and SHALL report the suite's own verdict, and it SHALL validate every OpenSpec change
strictly. It SHALL name the change that fails validation rather than reporting a bare failure.

#### Scenario: The suite passes

- **WHEN** the test suite prints `ALL PASS`
- **THEN** the skill reports that the suite passed, with the coach tool count the suite asserts

#### Scenario: The suite fails

- **WHEN** the test suite does not print `ALL PASS`
- **THEN** the skill reports the failing checks and does not claim the gate passed

#### Scenario: A change does not validate

- **WHEN** a change under `openspec/changes/` fails `openspec validate <change> --strict`
- **THEN** the skill names that change

#### Scenario: The environment is missing

- **WHEN** the environment the test suite needs cannot be read
- **THEN** the skill says so plainly instead of running the suite against nothing

### Requirement: The build skill produces the packaged artifacts

The build skill SHALL build the platform's sidecar using the repository's sidecar script with the
pinned interpreter environment, and SHALL build the desktop application and disk image using the
repository's application script. It SHALL report the artifacts' paths and sizes.

#### Scenario: The sidecar is built

- **WHEN** the sidecar script runs against its pinned virtual environment
- **THEN** a single-file executable for the host platform is produced at the path the application
  bundle expects

#### Scenario: The application and disk image are built

- **WHEN** the application script runs
- **THEN** the application bundle and a version-named disk image are produced under the build tree,
  and the skill reports both

### Requirement: The scan proves a bundle carries no secret

The scanning skill SHALL scan a named path or set of paths for the live key values and for tokens,
using the repository's scan script, and SHALL report one count per path. Its output SHALL NOT contain
a key value. It SHALL distinguish a clean result from a scan that could not read the values it
searches for.

#### Scenario: A bundle is scanned

- **WHEN** the scan runs over an application bundle and its embedded sidecar
- **THEN** it reports the number of live-key matches, token matches and secret filenames for each
  path, and no key value appears in the output

#### Scenario: The values cannot be read

- **WHEN** the scan cannot read the live values it searches for
- **THEN** it fails rather than reporting a clean result

### Requirement: The release skill is a pointer, not a second method

The release skill SHALL name the one local release script and SHALL NOT restate its steps as
instructions to be performed by hand. A release produced through the skill SHALL be the same release
the script produces: gated, built, scanned, installed, and published only when the owner runs the
commands it prints.

#### Scenario: A release is run through the skill

- **WHEN** the release script runs
- **THEN** the outcome is the script's own — the gates, the builds, the scan, the install, and the
  printed push and tag commands — and the repository is left unpushed and untagged

#### Scenario: The gate refuses

- **WHEN** the gate fails inside the script
- **THEN** no build stage runs, and the skill reports the script's own refusal message

### Requirement: The manual platform step is a skill and states its limits

Because no runner builds Windows, the Windows build SHALL be documented as a skill describing the
manual steps on a Windows machine, and that skill SHALL state plainly that the Windows build has
never been run and that it cannot be produced from macOS.

#### Scenario: The Windows skill is read

- **WHEN** an agent loads the Windows build skill
- **THEN** it receives the environment, the pinned versions and the scripts to run on Windows, and it
  is told that this build has never been performed and cannot be cross-built

### Requirement: The skills are discoverable and the guidance names them

The skills SHALL live in the repository's project skill directory, each in its own directory with a
`SKILL.md` carrying a description, so the agent can discover and load them. The repository's
guidance SHALL name the skills as the way the checks are run locally.

#### Scenario: Skills are discovered

- **WHEN** an agent works in this repository
- **THEN** the skills are advertised with their descriptions and can be loaded by their IDs

#### Scenario: The guidance is read

- **WHEN** a maintainer reads `.github/AGENTS.md`
- **THEN** it names the local skills as the way the checks, the build and the release are run
