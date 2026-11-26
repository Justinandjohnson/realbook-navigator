# Tasks

## 1. Author this change first, and prove the gap it fills

- [x] 1.1 Write the proposal, the spec delta and these tasks, and pass the validator before any file
  this change governs is created
  - Evidence: `cd /Users/jjohnson/Jazz && openspec validate local-skills --strict` →
    `Change 'local-skills' is valid`, run while the only thing on disk was
    `openspec/changes/local-skills/` itself — no `.opencode/skills/realbook-*` file existed yet.
- [x] 1.2 Record what the project's skill directory holds today, so the gap is a measurement and not
  an impression
  - Evidence: `ls -1 /Users/jjohnson/Jazz/.opencode/skills` → exactly six directories, all
    OpenSpec's own: `openspec-apply-change`, `openspec-archive-change`, `openspec-explore`,
    `openspec-propose`, `openspec-sync-specs`, `openspec-update-change`. `.opencode/commands/`
    holds only `opsx-{apply,archive,explore,propose,sync,update}.md`. Nothing mentioned the checks,
    the build, the scan or the release. No `opencode.json(c)` exists anywhere in the repository, so
    nothing overrides the default project `.opencode/skills` discovery.

## 2. The five skills, each delegating to a script that already exists

- [x] 2.1 `realbook-checks` — the gate: the test suite prints `ALL PASS`, and every change passes
  `openspec validate <change> --strict`
  - Evidence: `.opencode/skills/realbook-checks/SKILL.md` (2,656 b). The body gives the exact
    environment exports from `~/Library/LaunchAgents/com.jjohnson.realbook.plist`, the exact
    `cd /Users/jjohnson/Jazz/RealBook-App && /opt/homebrew/bin/python3 test_app.py`, the exact
    validation loop, what a good result is (`ALL PASS`, and `Change '<name>' is valid` for every
    change) and what a bad one is (any `FAIL` line; `FAILED <name>` — report the validator's words,
    never claim the gate passed). It says the three values are live secrets to export into the
    process and never print or copy anywhere, and that if the plist is missing a value the honest
    move is to stop. It closes by pointing at `release.sh`, which runs both gates first.
- [x] 2.2 `realbook-build` — the packaged sidecar (pinned virtual environment) and the application
  and disk image
  - Evidence: `.opencode/skills/realbook-build/SKILL.md` (2,709 b). Names
    `RealBook-App/src-tauri/scripts/build-sidecar.sh` with `RB_VENV` and the guard
    `import fitz, fastapi, uvicorn, numpy, onnxruntime`, and
    `RealBook-App/src-tauri/scripts/build-app.sh` with the two artifact paths and the note that the
    version lives in `RealBook-App/src-tauri/tauri.conf.json`. Carries the stale-sidecar trap and
    the rule to never `pkill -f server.py`.
- [x] 2.3 `realbook-secrets-scan` — the scan over a named path, with its counts and its refusal when
  the values cannot be read
  - Evidence: `.opencode/skills/realbook-secrets-scan/SKILL.md` (2,180 b). Names
    `RealBook-App/src-tauri/scripts/scan-for-secrets.sh <path> [<path> ...]`, the three paths a
    release scans, and the three outcomes as the script prints them: clean
    (`RESULT: no API keys found in any scanned path.`, every count 0, exit 0), a hit
    (`RESULT: KEYS FOUND - see the files listed above.`), and a scan that could not read its
    patterns (`ABORT: no key values were available - the scan would be meaningless`, exit 2, which
    is explicitly not a clean result).
- [x] 2.4 `realbook-release` — the one release script, named, with none of its steps restated
  - Evidence: `.opencode/skills/realbook-release/SKILL.md` (2,573 b). It says in as many words that
    `RealBook-App/src-tauri/scripts/release.sh` is the whole method, not to reimplement any part,
    and why (a second method written by hand is how a release drifts from the one that produced the
    earlier releases). It then only *describes* the six stages and what the script deliberately does
    not do — never push, never tag, macOS only — and points at `realbook-windows-build` for Windows.
- [x] 2.5 `realbook-windows-build` — the manual Windows step, with its honest limits
  - Evidence: `.opencode/skills/realbook-windows-build/SKILL.md` (2,772 b). Opens with "This has
    never been run." It gives the pinned toolchain as a table (Python 3.14.2, Rust 1.87.0,
    `@tauri-apps/cli@2.12.6`, PyInstaller 6.22.3, PyMuPDF 1.27.2.3, FastAPI 0.156.1, uvicorn 0.40.0)
    and names `openspec/changes/windows-release/design.md` §D6 as their authority, then the exact
    Git-Bash commands (venv, the pinned `pip install`, `build-sidecar.sh`, `build-app.sh`, the scan
    with the keys in the environment because Windows has no launch agent). It records that both
    scripts already handle Windows (`cygpath`, the `Scripts/python.exe` path, the
    `realbook-server-x86_64-pc-windows-msvc.exe` name, and `tauri.windows.conf.json` supplying the
    `msi`/`nsis` targets).
- [x] 2.6 Read every skill back and confirm each one names a real script at a real path, and that no
  skill carries a key, a token or a second copy of a version number
  - Evidence: all five present —
    `realbook-checks` 2,656 b, `realbook-build` 2,709 b, `realbook-secrets-scan` 2,180 b,
    `realbook-release` 2,573 b, `realbook-windows-build` 2,772 b. Each frontmatter `name` matches its
    directory, so the path-derived skill ID and the label agree, and each carries a `description`, so
    each is advertised. The only scripts any of them names are the four real ones under
    `RealBook-App/src-tauri/scripts/` — `build-app.sh`, `build-sidecar.sh`, `release.sh`,
    `scan-for-secrets.sh` — and all four exist on disk. The only `sk-` occurrences are prose: the
    phrase `any sk-… token` and the output label `sk- token matches: 0`. No key value, no token, and
    no application version string anywhere in the five. `allowed-tools` was deliberately left off all
    five: the field is optional, and a too-narrow allowlist would risk denying the very shell
    commands each skill exists to run.

## 3. The guidance names the skills

- [x] 3.1 Update `.github/AGENTS.md` so the loop's check step is the local skills rather than a
  described command
  - Evidence: `git diff --stat .github/AGENTS.md` → 1 file changed, 34 insertions(+), 11
    deletions(-). The intro now names the five skills as where the checks, the build and the release
    live; step 5 (the checks) is "It is the `realbook-checks` skill: …"; step 7 (release) is "The
    `realbook-release` skill runs one script, … and that script is the whole method"; a new section
    **The local skills** carries a five-row table (skill / what it runs / the script it runs); the
    local-and-hosted table's check, build and scan rows name their skills; and **One honest limit**
    names `realbook-windows-build` and says it documents the build for a Windows machine and has
    never been run. `grep -n "realbook-"` → the 13 expected lines.

## 4. Run what the skills describe, for real

- [x] 4.1 Load each skill through the skill mechanism and confirm the ID, the description and the
  body that come back are the ones written
  - Evidence: loading `realbook-checks` by ID from this session returned
    `Unable to load skill realbook-checks`. The cause is this session's working directory
    (`/Users/jjohnson/.config/openchamber/chats/…`), not the files: OpenCode discovers project skills
    by searching up from the current directory, so `/Users/jjohnson/Jazz/.opencode/skills` is not
    reachable here — and the repository's own six OpenSpec skills are equally absent from this
    session's advertised list, which is the corroboration. The files are well-formed for a session
    rooted in the checkout (2.6). Recorded as a mechanism fact in `VERIFICATION.md` §5 rather than
    worked around with a second, global copy of the same IDs.
- [x] 4.2 Run the gate the checking skill names, and confirm it reports the suite's own verdict and
  names no change as failing
  - Evidence: the skill's exact commands, run on macOS. The suite ended
    `PASS  the tool list and the page's actions agree in count  52 tools` / `ALL PASS`, with **0**
    `FAIL` lines. The validation loop printed `valid` for all ten changes — `band-playback`,
    `chart-editor`, `local-release`, `local-skills`, `practice-suite`, `repo-ops`, `solo-chart`,
    `songbook`, `voice-brief`, `windows-release` — with **0** failures.
- [x] 4.3 Run the scan the scanning skill names over the installed application and its embedded
  sidecar, and confirm the counts it reports
  - Evidence: `scan-for-secrets.sh "/Applications/RealBook Navigator.app"
    "/Applications/RealBook Navigator.app/Contents/MacOS/realbook-server"` →
    `key values read from the LaunchAgent plist`; `pattern file holds 2 non-empty key value(s)
    (values never printed)`; then for each path `live-key matches : 0`, `sk- token matches: 0`,
    `files named keys.json/.env in the tree: 0`; closing `RESULT: no API keys found in any scanned
    path.` with exit code 0.
- [x] 4.4 Confirm the release skill resolves to the one script on disk, and that the script's own
  gates refuse before any build stage when a gate is made to fail
  - Evidence: `RealBook-App/src-tauri/scripts/release.sh` is on disk and is the only release method
    the skill names. With a `PATH` shim that makes `openspec` fail on `practice-suite` alone, the
    script exited **1** after printing `ok  band-playback` / `ok  chart-editor` / `ok  local-release`
    / `ok  local-skills`, then `release stopped: openspec validate practice-suite --strict failed`,
    and it entered **0** `== build` stages. (Gate 1 passed in that same run before gate 2 stopped it;
    its own refusal, `release stopped: the test suite did not print ALL PASS` with 0 build stages,
    was proven in the v0.4.0 pass.)

## 5. Verification

- [x] 5.1 `openspec validate local-skills --strict` passes after the implementation, and every other
  change still validates
  - Evidence: `Change 'local-skills' is valid`, and all nine other changes valid as well (4.2).
- [x] 5.2 `test_app.py` still prints `ALL PASS` with the coach tool count unchanged
  - Evidence: `ALL PASS`, with the suite's own line
    `PASS  the tool list and the page's actions agree in count  52 tools` — 52, unchanged from
    v0.4.0.
- [x] 5.3 Write `VERIFICATION.md`: what was proved, on which platform, and exactly what was not
  - Evidence: `openspec/changes/local-skills/VERIFICATION.md` written. Platform: macOS on Apple
    silicon. It records the measured gap, the five skills and what each delegates to, the guidance
    change, the four runs above with their output, and an explicit "what was NOT verified" section:
    the skills were not loaded through the mechanism from this session (working directory), the
    Windows skill has never been run on Windows and no Windows installer exists, the scan is scoped
    to the two live key values plus `sk-` tokens, `release.sh` was not used to publish this change,
    and no browser work was involved.
