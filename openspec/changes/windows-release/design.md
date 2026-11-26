# Design

## Context

The desktop shell is `RealBook-App/src-tauri/` (Tauri 2, `tauri = "=2.11.1"`, `rust-version =
"1.87"`, `build.frontendDist = "../static"` so there is no JS build step). The application is a
FastAPI service (`RealBook-App/server.py`) frozen by PyInstaller into a single-file sidecar and
declared to Tauri as `bundle.externalBin: ["binaries/realbook-server"]`. See `proposal.md` — Why.

Constraints that shape the design:

- **Neither stage cross-compiles.** PyInstaller's own manual states that to support more than one
  operating system "you must install PyInstaller on each platform and bundle your app separately on
  each"; Tauri documents cross-compiling a Windows app on macOS only as "a last resort". So the
  Windows build has to happen on Windows.
- **The sidecar's name is part of the contract.** Tauri requires an external binary to exist as
  `<name>-<target-triple>` plus `.exe` on Windows, and `rustc --print host-tuple` (Rust 1.84+) is the
  tool that reports the triple. `build-sidecar.sh` already relies on both.
- **The scripts were written on one machine.** `build-sidecar.sh` had
  `APP="/Users/jjohnson/Jazz/RealBook-App"` and `LIB="/Users/jjohnson/Jazz/Library"`; `build-app.sh`
  had the same `APP`. A CI checkout lives at `D:\a\realbook-navigator\realbook-navigator`.
- **Windows has no LaunchAgent plist.** `scan-for-secrets.sh` reads the live key values with
  `/usr/libexec/PlistBuddy` from `~/Library/LaunchAgents/com.jjohnson.realbook.plist`, which does not
  exist on Windows; there, the values live in the environment.
- **The Windows build cannot be run here.** This machine is macOS/Apple Silicon. Everything the
  Windows path relies on was therefore checked against primary sources (the installed PyInstaller
  source, the Tauri documentation and config schema, the PyPI wheel index, the npm registry) rather
  than by building it. `VERIFICATION.md` records the split.

## Goals / Non-Goals

**Goals:**

- One matrix workflow that turns a `v*` tag into a macOS and a Windows installer set, with each
  platform's build running on its own runner.
- A build recipe that is identical on a developer's machine and on a CI runner, on both platforms.
- Zero behavioural change to the macOS build.

**Non-Goals:**

- Code signing, notarization, or an auto-updater. Neither installer is signed today.
- Installing WebView2 differently from the Tauri default (the default bootstrapper is used).
- Building the Windows sidecar from macOS, with Wine or `cargo-xwin`.
- Archiving the `practice-suite` change or touching the main specs.
- Changing `server.py`, the SPA, or the Rust shell.

## Decisions

### D1 — A GitHub Actions matrix, two runners, one matrix definition

`strategy.matrix` over `macos-latest` and `windows-latest`, each entry naming the platform. Chosen
over two separate jobs or two workflows because the *steps* are the same on both platforms — only the
runner, the artifact name and the paths of the collected installers differ — and a matrix keeps them
from drifting apart. `fail-fast: false` so a Windows failure still leaves the macOS build's logs and
artifacts to look at.

*Alternative considered:* cross-compile Windows from macOS with `cargo-xwin` + NSIS, as Tauri
documents. Rejected: it is documented as untested and a last resort, and it does not solve the harder
half — PyInstaller still cannot produce the Windows sidecar from macOS, and the sidecar is embedded in
the bundle. The two halves must be built on the same machine, so it has to be Windows.

### D2 — Windows bundle targets in `tauri.windows.conf.json`, not a CLI flag or a base-config edit

`bundle.targets` is `["app", "dmg"]` — macOS-only. Tauri automatically looks up and merges a
platform-specific configuration file (`tauri.windows.conf.json` for Windows) using JSON Merge Patch,
before any CLI merge. So a two-key file sets `"bundle": {"targets": ["msi", "nsis"]}` and the base
file is untouched: macOS keeps resolving `["app", "dmg"]` and the Windows build stops asking for the
two macOS targets. Arrays are replaced as a whole under Merge Patch, which is exactly the semantics
wanted (the Windows list *replaces* the macOS list rather than extending it).

*Alternatives considered:* (a) pass `--bundles msi,nsis` from `build-app.sh` — puts platform
knowledge in a shell script and makes the config the two sources of truth; (b) edit the base config
to `"targets": "all"` — changes what macOS bundles. Both rejected.

### D3 — Script paths derived from the script's own location

`build-sidecar.sh` and `build-app.sh` compute the repository root as
`REPO="$(cd "$(dirname "$0")/../../.." && pwd)"` and then
`APP="$REPO/RealBook-App"`, `LIB="${REALBOOK_LIBRARY_SRC:-$REPO/Library}"`. On this checkout that
resolves to `/Users/jjohnson/Jazz/RealBook-App` and `/Users/jjohnson/Jazz/Library` — the exact values
that were hard-coded — so the macOS recipe is byte-for-byte the same behaviour, and a checkout
anywhere else works with no hand edit. The `REALBOOK_LIBRARY_SRC` override is kept.

### D4 — Per-platform interpreter path and output name

PyInstaller's manual is explicit that a venv's console scripts live in `Scripts` on Windows and `bin`
elsewhere, so the interpreter is `$VENV/Scripts/python.exe` on Windows and `$VENV/bin/python` on
POSIX. In one-file mode PyInstaller writes `realbook-server.exe` on Windows, and Tauri requires that
to land as `realbook-server-<triple>.exe` — the `.exe` goes *after* the triple. `build-sidecar.sh` and
the guard in `build-app.sh` use one `EXE` variable so they cannot disagree.

### D5 — Paths are converted for the native PyInstaller process, and the data separator is left alone

The scripts run under `bash`. On Windows that is Git Bash, whose MSYS runtime rewrites arguments that
look like POSIX paths before a native Windows program sees them. Relying on that rewrite would make
the build depend on the runtime's heuristics, so the paths handed to PyInstaller
(`--distpath`, `--workpath`, `--specpath`, `--paths`, `--add-data`) are converted with
`cygpath -m` (mixed form, `D:/a/x`), which the MSYS heuristics leave alone and which native Python
accepts. The shell's own operations (`cd`, `mkdir`, `cp`, `ls`) keep the POSIX form, which bash and
coreutils understand.

`--add-data` keeps its colon (`source:dest`) on both platforms. That was checked rather than assumed:
in the installed PyInstaller 6.22.3, `SourceDestAction.__call__` splits on
`re.finditer(rf"(^\w:[/\\])|[:{os.pathsep}]", value)` and discards the drive-letter match, so on
Windows a colon separator is recognised as long as it is not a drive prefix. No separator change is
needed, and `:static` / `:coach` / `:fingerings` stay as they are.

### D6 — Pin what the macOS build proved, on both platforms

The macOS build that works used Python 3.14.2, PyInstaller 6.22.3, PyMuPDF 1.27.2.3, FastAPI 0.156.1
and uvicorn 0.40.0, with Rust 1.87.0 and Tauri CLI 2.12.6. The workflow installs those exact
versions, so a failing Windows build is a platform problem and not a version drift. The sidecar venv
is created *clean* and given exactly those four packages, which is the constraint
`build-sidecar.sh`'s header states: a venv that can see a developer's whole site-packages drags
unrelated libraries into the binary. `Cargo.lock` is already committed, so the Rust side is pinned
too.

The PyMuPDF pin is safe on Windows/CPython 3.14: PyPI lists
`pymupdf-1.27.2.3-cp310-abi3-win_amd64.whl`, a stable-ABI wheel that covers 3.10 and later. Tauri CLI
2.12.6 is published on npm as `@tauri-apps/cli@2.12.6`, and it is installed globally so the scripts'
bare `tauri` call resolves.

### D7 — `msi` and `nsis` both, because Windows has two installer flavours and the proposal promises both

NSIS produces the `-setup.exe`. WiX produces the `.msi`, and it needs the Windows VBSCRIPT optional
feature (`cscript`), which Tauri documents as enabled by default on most Windows installations;
`windows-latest` has it. Both are declared, so the Windows artifacts match the macOS pair.

### D8 — The secret scan is a platform branch, not a fallback chain

`scan-for-secrets.sh` gets one explicit branch: on macOS, if the LaunchAgent plist is readable and
`PlistBuddy` exists, read the key values from the plist exactly as before; otherwise read them from
`OPENAI_API_KEY` / `OPENROUTER_API_KEY` in the environment. There is still exactly one "did I get any
value" check, and the existing refusal (`exit 2`, "the scan would be meaningless") is unchanged —
the script fails loudly rather than reporting a clean bundle it did not check. The workflow gates the
step on the key secrets being configured and says so in the log when they are not; it never runs the
scan with nothing to search for.

### D9 — The release is attached from each platform's own build job

The release steps live in the build job, guarded by `startsWith(github.ref, 'refs/tags/')` and the
platform, rather than in a third job that downloads every platform's artifact and publishes once.
The reason is that a GitHub release asset must be a single file: a macOS `.app` is a directory tree
with symlinks and an executable bit, so round-tripping it through a Linux job as an *artifact* would
be a chance to damage it and could never be attached as an asset anyway. Attaching straight from the
runner that produced the file removes the second OS from the path. `overwrite_files` defaults to
true, so the two guarded steps can meet on the same release safely, and
`fail_on_unmatched_files: true` on each means a build that produced no installer fails loudly instead
of publishing a release with a missing platform.

### D10 — The sidecar venv lives in a `mktemp -d` directory, not `$runner.temp` in `env:`

`RB_VENV` is computed in the freeze step as `"$(mktemp -d)/venv"` and exported through
`$GITHUB_ENV`, rather than being declared once in the job's `env:`. Two reasons: the `runner` context
is not available to a job-level `env:` (`actionlint` rejects `env: RB_VENV: ${{ runner.temp }}/…`
outright — contexts available there are `github`, `inputs`, `matrix`, `needs`, `secrets`, `strategy`
and `vars`), and `mktemp -d` returns a path that bash and the native Python both accept, on either
platform, without a Windows/POSIX branch. The step asserts the interpreter exists before installing
anything, so a wrong venv layout fails immediately with a clear message.

### D11 — What the workflow is checked with

The finished workflow is checked with `actionlint` 1.7.10 with `shellcheck` 0.11.0 on `PATH`.
`actionlint` validates the workflow's expression contexts and also runs `shellcheck` over every
`run:` script; the check is not vacuous, which was confirmed by pointing it at a throwaway workflow
containing a deliberate `SC2086` and seeing it reported. The three shell scripts are additionally
checked directly with `shellcheck -S style`.

## Risks / Trade-offs

- **[The Windows build has never been run]** → Nothing here can execute it. Mitigation: every
  platform-dependent fact was read out of a primary source (PyInstaller 6.22.3's own
  `SourceDestAction`, Tauri's external-binary and platform-config documentation, the Tauri config
  JSON schema, PyPI's wheel list, the npm registry); the macOS path is left byte-equivalent and is
  re-run as evidence; and `VERIFICATION.md` states plainly which half is unverified.
- **[MSI fails for want of VBSCRIPT (`failed to run light.exe`)]** → Documented by Tauri as an
  optional-feature problem. `windows-latest` enables it. If it were missing, the fix is to enable the
  feature, not to drop the target; the workflow is written to produce both flavours.
- **[MSYS mangles a path despite the conversion]** → Converted paths are in Windows form before the
  native process is started, so there is nothing left for the heuristics to rewrite; the colon
  separator is accepted either way.
- **[PyInstaller's plain `:` data separator on Windows]** → Verified accepted (D5). If a future
  PyInstaller narrowed that, `os.pathsep` would be the fix; the pin means that cannot happen silently.
- **[The workflow publishes to a real remote]** → The release job is guarded by
  `startsWith(github.ref, 'refs/tags/')` and `permissions: contents: write`; it does nothing on a
  branch push. No tag is created by this change.
- **[Unpinned transitive dependencies]** → Only the four runtime packages are pinned. A transitive
  dependency could still move; the ledger is `pip freeze` output in the run log.

## Migration Plan

Nothing to migrate. The change is additive: new files, plus a path-portability edit to three shell
scripts whose behaviour on the existing checkout is identical. Rollback is deleting the workflow and
the Windows config and reverting the three scripts; the macOS app is unaffected throughout.

## Open Questions

None. Signing, notarization and auto-update are non-goals rather than deferred decisions, and no open
question would change the specs, the approach, or the task list.
