# Proposal

## Why

RealBook Navigator is about to have users who are not the owner: they will hit errors, want
features, and open reports. Right now there is no spine to manage any of that. The repository has
no `.github/` directory at all, the server reports no errors anywhere once it leaves the owner's
machine, there is no issue template to make a report actionable, and no dependency-update bot — so
a report arrives as free-text email, crashes are invisible, and every fix is manual.

This change adds the smallest, most standard GitHub-native machinery that makes the app
self-managing: reports arrive structured, crashes become issues, dependencies keep themselves
current, and a labelled issue can be handed to a coding agent that opens a pull request the owner
reviews, exactly like a teammate's.

## What Changes

- **Crash and error reporting, opt-in.** The server initialises the Sentry Python SDK when and only
  when `REALBOOK_SENTRY_DSN` is set. With the variable unset — the default, and how it runs today —
  behaviour is byte-for-byte unchanged. No DSN, token or key is ever written into the repository.
- **Structured issue intake.** GitHub issue forms (bug report + feature request) with a YAML
  config, so a report arrives with the fields an agent needs (app version, OS, what happened, how
  to reproduce), instead of a paragraph.
- **Dependency hygiene.** Dependabot watches the two ecosystems the repository actually has — pip
  (the Python server) and cargo (the Tauri shell). It is not pointed at npm, because there is no
  `package.json`.
- **The self-management loop, written down.** One short `.github/AGENTS.md` states the loop —
  a user reports → triage → a labelled issue is handed to a coding agent → it opens a PR → CI and
  review → the owner approves — and names the one current best agent-on-label tool
  (`anthropics/claude-code-action@v1`) and the exact two lines that turn it on with a key.

## Capabilities

### New Capabilities
- `repo-operations`: how the project runs itself once it has users — opt-in crash reporting that
  files an issue, structured issue intake, automated dependency updates, and the documented
  report → triage → agent → pull-request loop.

### Modified Capabilities
None — this is a new capability that sits beside the app's own specs and changes no app behaviour.

## Impact

- `RealBook-App/server.py` — one additive, guarded initialisation block; no route, no state and no
  output changes when reporting is off.
- `RealBook-App/requirements.txt` (or the dependency list) — `sentry-sdk` added as an optional
  runtime dependency, imported lazily inside the guard so the server still runs without it.
- `.github/ISSUE_TEMPLATE/` — `bug.yml`, `feature.yml`, `config.yml` (new).
- `.github/dependabot.yml` — pip + cargo (new).
- `.github/AGENTS.md` — the self-management loop and agent wiring (new).
- `.github/workflows/claude.yml` — the agent-on-label workflow, committed but inert until the key
  and label exist (new).
