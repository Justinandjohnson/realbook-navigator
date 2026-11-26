# Verification report — change `local-release`

Machine: this Mac (macOS, Apple silicon, `aarch64-apple-darwin`). Everything below was observed on
it, against the running system, not read off the source.

## 1. Why the hosted pipeline was dropped

- `gh run list` shows the two tag runs and the free bots side by side. `45747480125` (v0.3.0) and
  `45741546476` (v0.2.0) both `completed/failure` in **3 s**; `45747480125`'s jobs are
  `X windows in 2s` and `X macos in 1s`, each annotated *"The job was not started because recent
  account payments have failed or your spending limit needs to be increased."* No job ever ran.
- In the same list the repository-side bots complete: `pip in /RealBook-App` 1m24s success,
  `cargo in /RealBook-App/src-tauri` 1m17s success, `github_actions in /.` 41 s and 47 s success.
  So Actions works on this account; paid runner minutes are what is refused.
- Nothing in the repository could have changed that. It is an account billing state.

## 2. What was removed

- `.github/workflows/release.yml` and `.github/workflows/claude.yml` — `git rm`, and
  `ls .github/workflows` now reports no such directory.
- The `github-actions` updater in `.github/dependabot.yml`, with its header comment corrected. The
  `pip` and `cargo` updaters stay.
- `.github/AGENTS.md` rewritten for the local loop: no label-triggered hosted agent, no repository
  secret, no Settings → Actions permission prerequisite. A table now separates local from hosted
  and says which is which. The three `.github/ISSUE_TEMPLATE/` forms are byte-unchanged.
- The two earlier changes that asserted a hosted pipeline now say so: a superseding blockquote was
  added to `openspec/changes/windows-release/specs/release-pipeline/spec.md` and to
  `openspec/changes/repo-ops/specs/repo-operations/spec.md`. Both still pass `--strict`.

## 3. The one local release method

`RealBook-App/src-tauri/scripts/release.sh` (5,264 b, executable) is the whole recipe, in the order
it runs: **gate** on the test suite and on every change validating → **build** the sidecar only when
this platform's binary is missing, then the application and the disk image → **check** the built
bundle for the live keys → **install** into `/Applications` → **print** the push and tag commands.

### The gates refuse (both proved)

| Case | How | Result |
|---|---|---|
| gate 2 — a change does not validate | the real script run with an `openspec` shim on `PATH` that fails `practice-suite` | exit **1**; `release stopped: openspec validate practice-suite --strict failed`; **0** build stages reached |
| gate 1 — the tests do not pass | the same script with only its test command substituted to a fixed failing value (`/tmp/rbshim/release-gate1.sh`, one line) | exit **1**; `release stopped: the test suite did not print ALL PASS`; **0** build stages reached |

### The happy path (one full run)

```
gate 1/2  the test suite            -> ALL PASS
gate 2/2  every OpenSpec change     -> nine changes, ok
build     sidecar (aarch64-apple-darwin) -> present, reused: 68M
build     application + disk image (0.3.0)
          RealBook Navigator.app              77.89 MiB
          RealBook Navigator_0.3.0_aarch64.dmg 75.34 MiB
check     the built bundle carries no secret
          .app 0/0/0   its realbook-server 0/0/0   the bundle tree 0/0/0
          RESULT: no API keys found in any scanned path.
install   /Applications/RealBook Navigator.app  78M, version 0.3.0
publish   printed: git push origin master / git tag -a v0.3.0 / git push origin v0.3.0
```

Immediately afterwards `git log --oneline -1` was still `5f55313` and `git tag` was still
`v0.1.0 v0.2.0 v0.3.0` — the script pushed and tagged nothing. The scan reads the live values from
the launch agent into a file that is never printed and is removed on exit; the run's own output shows
only counts and `pattern file holds 2 non-empty key value(s) (values never printed)`.

### A defect that run did not catch, and the packaged smoke did

That first run **reused** a sidecar built at 21:10, while `server.py`, `static/index.html`,
`static/band-render.js` and `band/arrange.py` were all newer than it. Reusing it looked like the
intended "do not redo work that is already done", and it was wrong: the sidecar freezes the server
and the static directory, so the packaged application then served the previous release's code —
`/static/band-render.js` → **404**, `/api/grid/rb1/46?instrument=C&title=AUTUMN IN NEW YORK` → **422**,
a `"6/8"` arrangement → **400**. It was found by launching the packaged bundle and probing it, not by
reading the script.

`release.sh` now rebuilds the sidecar whenever any source it freezes is newer than the binary
(`find "${SIDECAR_INPUTS[@]}" -newer "$SIDECAR"`), and the spec delta gained the matching scenario.
The next run reported `rebuilding: a source it freezes is newer than it`, rebuilt it, and the same
three probes against the freshly built 0.4.0 application answered **200**, **200** (with `page_read 40`,
32 bars, 54 cells) and **200 with `meter [6, 8]`**.

## 4. Every change still validates

`practice-suite`, `repo-ops`, `voice-brief`, `solo-chart`, `windows-release`, `songbook`,
`band-playback`, `chart-editor`, `local-release` → each `Change '<name>' is valid` under `--strict`.

`test_app.py` with `REALBOOK_HOME`/`OPENAI_API_KEY`/`OPENROUTER_API_KEY` exported from
`~/Library/LaunchAgents/com.jjohnson.realbook.plist` → `ALL PASS`, `52 tools`.

No workflow file remains anywhere (`find . -name '*.yml' -path '*workflows*'` → nothing). The only
surviving mentions of a hosted pipeline are prose in the superseded `windows-release` change.

## 5. What was NOT verified, plainly

- **No Windows installer is produced by anything.** Tauri and PyInstaller cannot cross-compile, so a
  Windows build is a manual step on a Windows machine. Until that is done, a release carries the
  macOS application and disk image only. This is stated in the script's own closing output and in
  `.github/AGENTS.md`.
- **The script was driven on this machine only**, and only while the launch agent holds the three
  values. Its guard for a missing launch agent or a missing value was read, not executed (running it
  would have meant lying to the machine about the plist).
- The disk image's drag-to-`/Applications` flow was not driven; the script installs with `ditto`
  directly, which is what the last three releases did by hand.
- The script prints the publish commands but was not used to publish this change: the commit, the
  push and the tag were made deliberately, by hand, after this report.
