# Verification report — change `local-skills`

## 1. Platform

Everything here was run on this machine: macOS on Apple silicon
(`aarch64-apple-darwin`, the triple the build scripts print with
`rustc --print host-tuple` and the one in the disk-image name). Nothing was run
on Windows, and no hosted runner was used — there is none.

## 2. The gap, measured before anything was written (task 1.2)

`/Users/jjohnson/Jazz/.opencode/skills/` held exactly six directories at the
start of this change:

    openspec-apply-change   openspec-archive-change   openspec-explore
    openspec-propose        openspec-sync-specs       openspec-update-change

All six are OpenSpec's own skills. `.opencode/commands/` holds only
`opsx-{apply,archive,explore,propose,sync,update}.md`. **Nothing in the project
skill directory mentioned the checks, the build, the secret scan or the
release**, so an agent could not discover that any of them existed and would
invent ad-hoc commands that drift from the scripts which produced v0.1.0
through v0.4.0. There is no `opencode.json`/`opencode.jsonc` anywhere in the
repository, so nothing overrides the default project `.opencode/skills`
discovery.

## 3. What was added, and what each one delegates to

Five skills, one directory each, every one of them running a script that already
exists rather than restating it:

| Skill | Runs |
|---|---|
| `realbook-checks` | `test_app.py` and `openspec validate <change> --strict` |
| `realbook-build` | `src-tauri/scripts/build-app.sh` (and the sidecar script it calls) |
| `realbook-secrets-scan` | `src-tauri/scripts/scan-for-secrets.sh` |
| `realbook-release` | `src-tauri/scripts/release.sh` — named as the whole method |
| `realbook-windows-build` | the same two build scripts, run on Windows |

Every skill was read back (task 2.6) and checked mechanically: `name` matches its
directory on all five, so the path-derived skill ID and the label agree; each
carries a `description`, so each is advertised; the only scripts any of them
names are the four real ones under `RealBook-App/src-tauri/scripts/`, and all
four exist on disk.

**No secret is in any skill.** The only `sk-` occurrences in the whole set are
prose — the phrase `any sk-… token` in `realbook-secrets-scan/SKILL.md` and that
skill's own output label `sk- token matches: 0`. No skill carries a key value, a
token, or a second copy of the application version (which lives only in
`RealBook-App/src-tauri/tauri.conf.json`; no skill repeats it). **No skill
declares `allowed-tools`** — that field is optional, and a too-narrow allowlist
would risk denying the very shell commands each skill exists to run.

## 4. The guidance names the skills (task 3.1)

`.github/AGENTS.md` changed by **34 insertions and 11 deletions**. Step 5 (the
checks) and step 7 (the release) now name `realbook-checks` and
`realbook-release`; a new section **The local skills** carries the five-row
table above; the local/hosted table's check, build and scan rows name their
skills; and **One honest limit** names `realbook-windows-build` and says it has
never been run.

## 5. Run for real (tasks 4.1–4.4)

### 4.1 Loading a skill by ID

Loading `realbook-checks` from **this** session failed:
`Unable to load skill realbook-checks`. The cause is this session's working
directory (`/Users/jjohnson/.config/openchamber/chats/…`), not the files: OpenCode
discovers project skills by searching up from the current directory, so
`/Users/jjohnson/Jazz/.opencode/skills` is not reachable here. The corroboration
is that the repository's **own six OpenSpec skills are equally absent** from this
session's advertised list — none of the eleven project skills is visible from a
chat directory outside the checkout. A session whose working directory is the
checkout discovers them by ID. This is a mechanism fact, recorded rather than
worked around: the project skill directory is the right home, and adding a second
global source would duplicate the IDs.

### 4.2 The gate

Exactly the commands the `realbook-checks` skill documents. The suite's last
lines were

    PASS  the tool list and the page's actions agree in count  52 tools

    ALL PASS

`FAIL` lines: **0**. Every change validated, with **0** failures:

    valid  band-playback   chart-editor   local-release   local-skills
           practice-suite  repo-ops       solo-chart      songbook
           voice-brief     windows-release

### 4.3 The scan

`scan-for-secrets.sh` over `/Applications/RealBook Navigator.app` and its
embedded `Contents/MacOS/realbook-server`:

    key values read from the LaunchAgent plist
    pattern file holds 2 non-empty key value(s) (values never printed)
    == /Applications/RealBook Navigator.app ==
       live-key matches : 0
       sk- token matches: 0
       files named keys.json/.env in the tree: 0
    == /Applications/RealBook Navigator.app/Contents/MacOS/realbook-server ==
       live-key matches : 0
       sk- token matches: 0
       files named keys.json/.env in the tree: 0
    RESULT: no API keys found in any scanned path.

Exit code **0**. The two live values were read at run time into a mode-600 file
that was never printed and is removed on exit.

### 4.4 The release skill's script refuses before it builds

`RealBook-App/src-tauri/scripts/release.sh` is on disk and is the only release
method. With a `PATH` shim that makes `openspec` fail on `practice-suite` alone,
the script exited **1**, printing

       ok  band-playback
       ok  chart-editor
       ok  local-release
       ok  local-skills

    release stopped: openspec validate practice-suite --strict failed

and entering **0** build stages. Gate 1 (the test suite) passed first in that same
run, which is why the failure is gate 2's. In the v0.4.0 pass the same script was
also shown to refuse at gate 1 when the test command is made to fail
(`release stopped: the test suite did not print ALL PASS`, 0 build stages).

## 6. Validation after the fact

- `openspec validate local-skills --strict` → **`Change 'local-skills' is valid`**,
  and all nine other changes still validate (see 4.2).
- `test_app.py` → **`ALL PASS`**, coach tool count **52**, unchanged from v0.4.0.

## 7. What was NOT verified

- **The skills were not loaded through the mechanism from this session.** Loading
  by ID works from a session whose working directory is the checkout; that was not
  observed directly in this pass (see 4.1). What *was* checked is that every file
  is laid out exactly as the OpenCode skill documentation requires — `SKILL.md`
  in its own directory, `name` matching the directory, a `description` present.
- **The macOS/Windows split is only half exercised.** The macOS build and
  install path is proven many times over (v0.1.0–v0.4.0); the
  `realbook-windows-build` skill **has never been run on Windows**, and says so
  in its own body. No Windows installer exists.
- **The scan is scoped.** It proves the bundle carries neither of the two live
  key values nor an `sk-…` token, and lists `keys.json`/`.env` files. It does not
  hunt for other secret shapes.
- **The release script was not used to publish this change.** The reference
  happy-path run is the v0.4.0 one; the commit, push and tag for this change were
  made by hand, and `release.sh` still never pushes and never tags.
- **No browser work.** This change touches skills and a Markdown guide only, so
  no page, phone or desktop viewport was exercised.

## 8. Running these checks yourself

    cd /Users/jjohnson/Jazz
    RealBook-App/src-tauri/scripts/release.sh        # gates, builds, scans, installs, prints

or the pieces alone:

    cd RealBook-App && /opt/homebrew/bin/python3 test_app.py    # needs the launch agent's environment
    cd /Users/jjohnson/Jazz && openspec validate <change> --strict
    RealBook-App/src-tauri/scripts/scan-for-secrets.sh "<path>"
