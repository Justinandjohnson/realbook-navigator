# Proposal

## Why

The hosted pipeline is gone — the `local-release` change removed both workflows and stood up one
local release script — and the owner asked for the handling to be skills: *"everyhing should be
skills and stuff for that. handling."*

What exists today is three shell scripts (`build-sidecar.sh`, `build-app.sh`,
`scan-for-secrets.sh`), one release script that composes them (`release.sh`), and a prose
description of the loop in `.github/AGENTS.md`. Nothing in the project's skill directory mentions
any of it, so an agent working in this repository cannot discover that the checks exist, let alone
run them: the only source is a markdown file a person has to open. The practical result is that a
check gets skipped, or an ad-hoc command gets invented that drifts from the script that actually
produced the last four releases.

## What Changes

- **Five project skills are added under `.opencode/skills/`**, each with a description so OpenCode
  advertises it and the agent can load it by ID:
  - `realbook-checks` — run the gate: the test suite prints `ALL PASS`, and every OpenSpec change
    passes `openspec validate <change> --strict`.
  - `realbook-build` — build the packaged sidecar and the desktop application and disk image.
  - `realbook-secrets-scan` — scan a built bundle for the live keys and for tokens.
  - `realbook-release` — the whole local release, exactly as `release.sh` defines it.
  - `realbook-windows-build` — the manual Windows step, which no runner performs.
- **Every skill delegates to the repository's own scripts.** Not one of them reimplements a step,
  re-derives a path or holds a second copy of the version; each names the script to run and what a
  good result looks like. The release skill in particular points at the one script and repeats none
  of its logic, so there is still exactly one method.
- **The guidance names the skills** so a reader gets from the loop to the thing that runs it.
- **Nothing hosted is introduced and no secret is written anywhere.** The checks read the
  environment the launch agent already holds; no key value appears in a skill, a script or an output.

## Capabilities

### New Capabilities

- `local-skills`: the checks, the build, the secret scan and the release are discoverable local
  skills, and each one delegates to the repository's existing scripts rather than restating them.

### Modified Capabilities

None.

## Impact

- **Added:** `.opencode/skills/{realbook-checks,realbook-build,realbook-secrets-scan,realbook-release,realbook-windows-build}/SKILL.md`,
  and this change's own artifacts.
- **Modified:** `.github/AGENTS.md` (it names the skills).
- **Not touched:** `server.py`, `static/`, `importer.py`, the sidecar recipe, `release.sh` or any
  dependency. No new package, no new download, no secret.
