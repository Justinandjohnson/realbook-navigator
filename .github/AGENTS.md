# How RealBook Navigator manages itself

This repository is run as a one-person project with an agent as the teammate. The intake and the
record live on GitHub; the work and the release happen on this machine. Nothing here needs a hosted
build runner, a repository secret, or a settings toggle.

The checks, the build and the release are local **skills** (`.opencode/skills/`), so an agent finds
them by name instead of inventing commands: `realbook-checks`, `realbook-build`,
`realbook-secrets-scan`, `realbook-release`, `realbook-windows-build`,
`realbook-mobile`.

## The loop

```
user reports  ->  it arrives structured  ->  triage  ->  label the issue "ai-fix"
     ->  you hand the issue to a local agent session  ->  it opens a pull request
     ->  the checks run locally  ->  you read the PR and approve  ->  merge
     ->  a release is built here by one script
```

Each step is a real, verifiable thing in this repo:

1. **Report.** A user opens an issue through a form (`.github/ISSUE_TEMPLATE/`), so it arrives
   with the app version, OS, what happened, and how to reproduce — not a paragraph.
2. **Crash reports file themselves.** With `REALBOOK_SENTRY_DSN` set, an unhandled exception in the
   server becomes a Sentry issue. Link that issue into the report (or let Sentry's GitHub
   integration reference it) so the report carries the stack trace.
3. **Triage.** You read the report and decide. Labels: `bug` / `enhancement` (from the form),
   `triage` (unreviewed), `ai-fix` (**hand this to the agent**), `wontfix`.
4. **The agent.** The **`ai-fix`** label marks the issue as ready to hand over. You give the issue
   to a **local agent session** (an OpenCode session in this checkout, or the `report` skill for a
   bug in OpenCode itself). The agent works in a branch and opens a **pull request**. It never
   pushes to `master`.
5. **The checks.** The run before a merge is the same one a release uses. It is the
   `realbook-checks` skill: `cd RealBook-App && /opt/homebrew/bin/python3 test_app.py` must print
   `ALL PASS`, and every change must pass `openspec validate <change> --strict`. A pull request is a
   sharing point, not a build queue.
6. **You approve.** Nothing merges without your approval. Reviewing a PR is the same as reviewing a
   teammate's.
7. **Release.** The `realbook-release` skill runs one script,
   `RealBook-App/src-tauri/scripts/release.sh`, and that script is the whole method. It gates on
   the tests and on every change validating, builds the sidecar when it is missing or a source it
   freezes is newer than it, builds the application and the disk image, scans the built bundle for
   the live keys, installs the
   application into `/Applications`, and then **prints** the push and tag commands. It never pushes
   and never tags.

## The local skills

The checks, the build and the release are `.opencode/skills/<id>/SKILL.md`, one directory each, and
every one of them **runs a script that already exists** rather than restating it — so there is still
exactly one method for each step:

| Skill | What it runs | The script |
|---|---|---|
| `realbook-checks` | the merge gate: the suite, then every change validating | `test_app.py`, `openspec validate` |
| `realbook-build` | the packaged build | `src-tauri/scripts/build-app.sh`, with the sidecar script it calls |
| `realbook-secrets-scan` | prove a bundle carries no live key and no token | `src-tauri/scripts/scan-for-secrets.sh` |
| `realbook-release` | the whole local release, end to end | `src-tauri/scripts/release.sh` |
| `realbook-windows-build` | the manual Windows installers (never run) | the same two build scripts, on Windows |

An agent working in this checkout finds them by name; nothing else has to be installed or set up.

## Handing an issue to the agent

There is no label-triggered bot, and none is needed: the agent is the session you are already
talking to. Give it the issue number or the text, and it can read the repository, make the change in
a branch, run the checks, and open the pull request. The `ai-fix` label is the marker you leave on
an issue to say "this is approved to work on"; it costs nothing and triggers nothing by itself.

If you later want the label to start an agent automatically, that is a hosted runner and a paid
plan — which is exactly what this project chose not to depend on.

## What is local and what is hosted

| Piece | Where it runs | Cost |
|---|---|---|
| Issue intake (the forms) | GitHub | free |
| Dependabot (`pip`, `cargo`) | GitHub | free |
| The agent's work | a local session on this machine | your own model spend |
| The checks — the `realbook-checks` skill | this machine | free |
| The build — the `realbook-build` skill (sidecar, application, disk image) | this machine | free |
| The secrets scan — the `realbook-secrets-scan` skill | this machine | free |

There is deliberately **no GitHub Actions workflow**: this account's runner minutes are refused
("recent account payments have failed or your spending limit needs to be increased"), so a
tag-triggered pipeline never started a single job. The two workflows that existed for that were
removed in the `local-release` change, and Dependabot no longer tracks Actions versions.

## One honest limit

Nothing automated builds the **Windows** installers, and the `realbook-windows-build` skill cannot
do it from here either — it documents the build for a Windows machine and has never been run. Tauri and PyInstaller cannot cross-compile, so
that build has to run on a Windows machine. Until it is done on one, a release carries the macOS
application and disk image and no Windows installer — and it says so, rather than implying a
Windows build that does not exist.
