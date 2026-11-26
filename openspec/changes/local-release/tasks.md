# Tasks

## 1. Prove the blocker and record it

- [x] 1.1 Show that both tag-triggered runs failed before any job started, with the billing annotation, and that the repository-side bots still run
  - Evidence: `gh run list` — `45747480125` ('RealBook Navigator v0.3.0…', event `push`, tag `v0.3.0`) and `45741546476` ('…package the solo transcriber…', tag `v0.2.0`) both `completed/failure` in **3s**. `gh run view 45747480125` → `X windows in 2s (ID 139666946975)`, `X macos in 1s (ID 139666947373)`, both annotated *"The job was not started because recent account payments have failed or your spending limit needs to be increased. Please check the 'Billing & plans' section in your settings"*. The same `gh run list` shows the free repository-side bots completing: `pip in /RealBook-App - Update #1731577873` 1m24s success, `cargo in /RealBook-App/src-tauri` 1m17s success, `github_actions in /.` 41s and 47s success.
- [x] 1.2 Confirm that no configuration inside the repository can lift that block, so the pipeline itself is what is removed
  - Evidence: the annotation names the account's payments/spending limit, not the workflow, the runner image or the triggers; the jobs never started, so there is no log to read and nothing in `.github/` to change that would matter. That Actions itself works on this account is shown by the Dependabot runs above completing, so it is paid runner minutes specifically that are refused.

## 2. Author this change first

- [x] 2.1 Write proposal, tasks and the `local-release` spec delta, and pass the validator before any file it governs is touched
  - Evidence: `cd /Users/jjohnson/Jazz && openspec validate local-release --strict` → `Change 'local-release' is valid` (run before the first governed file was written; the only files that existed were this change's own four).

## 3. Remove the hosted-runner automation

- [x] 3.1 Delete the two workflows
  - Evidence: `git rm .github/workflows/release.yml .github/workflows/claude.yml`; `ls .github/workflows` → `No such file or directory`.
- [x] 3.2 Stop Dependabot tracking Actions versions, and fix its header comment to say why
  - Evidence: the `github-actions` updater is gone from `.github/dependabot.yml` and its header now reads: *"There is deliberately NO \"github-actions\" entry either: the hosted workflows were removed by the `local-release` change (the account's runner minutes are refused, so no job ever started), and with them went the only reason to track Actions versions."* The `pip` and `cargo` updaters are untouched.
- [x] 3.3 Confirm nothing else in `.github/` needs a runner and that the issue forms are untouched
  - Evidence: `find .github -type f` → `AGENTS.md`, `ISSUE_TEMPLATE/bug.yml`, `ISSUE_TEMPLATE/config.yml`, `ISSUE_TEMPLATE/feature.yml`, `dependabot.yml`. Only `AGENTS.md` described a runner, and it was rewritten (5.1). The three issue forms are byte-unchanged.

## 4. One local release method

- [x] 4.1 Write `RealBook-App/src-tauri/scripts/release.sh`: gate on the test suite and on every change validating, build the sidecar when it is missing or older than the sources it freezes, build the app and the disk image, scan the built bundle for the live keys, install into `/Applications`, then print the push and tag commands
  - Evidence: `RealBook-App/src-tauri/scripts/release.sh`, 5,264 b, mode `-rwxr-xr-x`, alongside `build-app.sh`, `build-sidecar.sh`, `scan-for-secrets.sh`. It reads the three values from `~/Library/LaunchAgents/com.jjohnson.realbook.plist` (never printing them), refuses with `die` when a value or the plist is missing, and ends by printing the push/tag commands instead of running them.
- [x] 4.2 Prove the gates refuse: a failing test run and an invalid change must stop the release before anything is built
  - Evidence: (a) gate 2, against the real script, with an `openspec` shim on `PATH` that fails `practice-suite` → exit **1**, tail `release stopped: openspec validate practice-suite --strict failed`, and **0** `== build` stages reached (the shim run also re-proved gate 1 passes, since the earlier names printed `ok`). (b) gate 1, the same script with only its test command substituted to a fixed failing value (`/tmp/rbshim/release-gate1.sh`, one line changed) → exit **1**, `release stopped: the test suite did not print ALL PASS`, **0** `== build` stages reached.
- [x] 4.3 Prove the happy path builds, scans and installs, and that it prints the commands instead of running them (the repository is left unpushed by the script)
  - Evidence: a full run printed, in order: `gate 1/2 the test suite` then `gate 2/2 every OpenSpec change validates` with nine `ok` lines; `build sidecar (aarch64-apple-darwin)` → `present, reused: 68M`; `build application and disk image (version 0.3.0)` → `RealBook Navigator.app (77.89 MiB)` and `RealBook Navigator_0.3.0_aarch64.dmg (75.34 MiB)`; `check the built bundle carries no secret` → 0 live-key, 0 `sk-`, 0 `keys.json`/`.env` on the `.app`, its embedded sidecar and the bundle tree, `RESULT: no API keys found in any scanned path.`; `install into /Applications` → `/Applications/RealBook Navigator.app ( 78M, version 0.3.0)`; then the printed `git push origin master` / `git tag -a v0.3.0 …` / `git push origin v0.3.0`. Immediately after, `git log --oneline -1` → `5f55313` and `git tag` → `v0.1.0 v0.2.0 v0.3.0`, i.e. the script pushed and tagged nothing.
- [x] 4.4 Prove a stale sidecar is never shipped
  - Evidence: found by driving the packaged application, not by reading. The first full run **reused**
    a sidecar built at 21:10, while `server.py`, `static/index.html`, `static/band-render.js` and
    `band/arrange.py` were all newer. The packaged application then proved what that means: launched
    with `REALBOOK_HOME=/Users/jjohnson/Jazz` it served `/static/band-render.js` → **404**,
    `/api/grid/rb1/46?instrument=C&title=AUTUMN IN NEW YORK` → **422** and a `"6/8"` arrangement →
    **400** — the previous release's code inside the new bundle. `release.sh` now rebuilds the sidecar
    whenever any source it freezes is newer than the binary (`find "${SIDECAR_INPUTS[@]}" -newer
    "$SIDECAR"`), and the next run reported `rebuilding: a source it freezes is newer than it`. The
    same three probes against the rebuilt 0.4.0 application then answered **200**, **200** (with
    `page_read 40`, 32 bars, 54 cells) and **200 with `meter [6, 8]`**.

## 5. Rewrite the guidance for the local loop

- [x] 5.1 Rewrite `.github/AGENTS.md`: the loop runs on this machine — a report becomes an issue, the issue is handed to a local agent session, the agent opens a pull request, the owner approves — with no hosted secret and no Actions settings prerequisite
  - Evidence: `.github/AGENTS.md` rewritten. The loop diagram ends `… hand the issue to a local agent session → it opens a pull request → the checks run locally → …`; step 4 is "The agent" via a local session (with the `ai-fix` label as a marker that triggers nothing); the `anthropics/claude-code-action@v1` section, its secret, its label prerequisite and its Settings → Actions → Workflow permissions prerequisite are all gone; a table now names which piece is local and which is hosted (issue intake and Dependabot hosted and free; the agent, the checks, the build and the scan local); and "One honest limit" states plainly that nothing automated builds Windows.
- [x] 5.2 Annotate `windows-release`'s release-pipeline spec and `repo-ops`' repo-operations spec as superseded by this change, naming what replaces them
  - Evidence: a blockquote was inserted directly under `# Spec Delta` in `openspec/changes/windows-release/specs/release-pipeline/spec.md` ("Superseded by the `local-release` change… a release is now built, checked, scanned and installed on this machine by `RealBook-App/src-tauri/scripts/release.sh`, and no automation builds Windows: that is a manual step on a Windows machine") and in `openspec/changes/repo-ops/specs/repo-operations/spec.md` ("Superseded in part… the label-triggered hosted agent… the loop that does work is local… everything else in this delta — the crash reporting, the structured intake, the dependency updates — stands"). Both still validate (6.1).

## 6. Verify

- [x] 6.1 Every change still validates under `--strict`, including the two annotated ones
  - Evidence: `practice-suite`, `repo-ops`, `voice-brief`, `solo-chart`, `windows-release`, `songbook`, `band-playback`, `chart-editor`, `local-release` → each `Change '<name>' is valid`.
- [x] 6.2 `test_app.py` prints `ALL PASS`
  - Evidence: `cd RealBook-App && /opt/homebrew/bin/python3 test_app.py` with `REALBOOK_HOME`/`OPENAI_API_KEY`/`OPENROUTER_API_KEY` exported from the launch agent → tail `PASS the tool list and the page's actions agree in count  52 tools` then `ALL PASS`. (The release script's own gate 1 run consumed the same check twice more, in the refusal proof and in the happy path.)
- [x] 6.3 No workflow file remains, and a search of the whole repository finds no workflow that would require hosted runner minutes
  - Evidence: `find . -name '*.yml' -path '*workflows*'` → no output; `ls .github/workflows` → no such directory. A repo-wide grep for `runs-on:` / `actions/checkout` / `workflow_dispatch` (excluding `.opencode/`) returns only **prose** inside the superseded `windows-release` change — `tasks.md:60`, `VERIFICATION.md:118` and `VERIFICATION.md:148` — never a workflow file.
- [x] 6.4 The scan over the freshly built bundle reports no live key, no `sk-` token and no `keys.json`/`.env`
  - Evidence: the happy-path run's own scan stage, over the `.app`, its embedded `realbook-server` and the whole bundle tree: `live-key matches: 0`, `sk- token matches: 0`, `files named keys.json/.env in the tree: 0`, `RESULT: no API keys found in any scanned path.`
- [x] 6.5 Write `VERIFICATION.md`: what was proved, on which machine, and what was NOT — that no automation builds Windows, and that the script was driven end to end
  - Evidence: `openspec/changes/local-release/VERIFICATION.md`.
