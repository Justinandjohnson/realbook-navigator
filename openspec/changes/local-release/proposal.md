# Proposal

## Why

The repository carries two GitHub Actions workflows, and neither can run on this account. Both were
tag-triggered at `v0.2.0` and `v0.3.0`, and both runs died in three seconds with the same
account-level annotation: *"The job was not started because recent account payments have failed or
your spending limit needs to be increased."* No job ever started, so there is no build failure to
fix and nothing in the repository that could fix it. Meanwhile the free, repository-side bots
(Dependabot's `pip`, `cargo` and `github_actions` updaters) do complete, which is the evidence that
it is paid runner minutes specifically that are refused, not Actions as a whole.

The owner has asked, plainly, not to pay for this: *"can we skip using this github action all
togehter? I don't wanna have to pay. everyhing should be skills and stuff for that. handling."*
The macOS release already builds entirely on this machine — `build-sidecar.sh`, `build-app.sh` and
`scan-for-secrets.sh` are the whole recipe, and the last three releases were produced with them —
so the hosted runner is not earning its keep for macOS at all. Windows is the one thing it could
have added, and it cannot be cross-built from macOS: that build has to happen on a Windows machine
either way.

## What Changes

- **The two workflows are removed**: `.github/workflows/release.yml` and `.github/workflows/claude.yml`.
  Nothing else in `.github/` requires a runner, so the issue forms stay.
- **A local release script becomes the one method**: `RealBook-App/src-tauri/scripts/release.sh`
  gates on the test suite and on every OpenSpec change validating, builds the sidecar if it is
  missing, builds the application and the disk image, scans the built bundle for the live keys,
  installs the bundle into `/Applications`, and **prints** the exact commands to push the commit and
  push the tag. It never pushes and never tags by itself — publishing stays a deliberate act.
- **The repository's own guidance is rewritten for the local loop**: `.github/AGENTS.md` no longer
  describes a label-triggered hosted agent or an Actions settings prerequisite. It describes the
  loop that actually works here — a report becomes an issue, the issue is handed to a local agent
  session, the agent opens a pull request, the owner reads it and approves — with no secret and no
  hosted runner involved.
- **Dependabot stops tracking Actions versions** because there are no longer any Actions to track;
  the `pip` and `cargo` updaters stay.
- **The two changes that assert the workflows exist are annotated as superseded** —
  `openspec/changes/windows-release/specs/release-pipeline/spec.md` (its "built on each platform's
  own machine from one tag" requirement now describes a manual Windows build) and
  `openspec/changes/repo-ops/specs/repo-operations/spec.md` (its agent-on-label requirement is
  replaced by the local loop).
- **The honest limit is recorded, not implied**: with no hosted runner, no automation builds the
  Windows installers. A Windows build is a manual step on a Windows machine, and until it is done
  there is no Windows installer to publish.

## Capabilities

### New Capabilities

- `local-release`: how a release of this application is built, checked, installed and published
  from this machine, with no hosted runner and no spend.

### Modified Capabilities

- None. `openspec/specs/` is empty (no change has been archived), so the two earlier changes are
  annotated in place rather than modified through a spec delta that would not resolve.

## Impact

- Removed: `.github/workflows/release.yml`, `.github/workflows/claude.yml` (and the `github-actions`
  entry in `.github/dependabot.yml`).
- Added: `RealBook-App/src-tauri/scripts/release.sh`; the change directory itself.
- Rewritten: `.github/AGENTS.md`, the Dependabot header comment, and a superseded note in two
  earlier change specs.
- No application code, no dependency, and no test changes. The scan keeps its rule that the live key
  values are read at run time into a file that is never printed and is removed on exit.
- Windows installers are no longer produced by any automation; macOS installers are produced exactly
  as they are today.
