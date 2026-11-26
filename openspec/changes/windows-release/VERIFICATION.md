# Verification report — change `windows-release`

What was actually run, on which machine, and what could not be. Every claim below names the
evidence it comes from. The Windows half of this change has never been executed: there is no Windows
machine here, so section 5 says exactly which facts were instead confirmed against a primary source
and which are still assumptions.

| | |
|---|---|
| Branch | `feat/windows-release` |
| Worktree | `/private/var/folders/yw/tx9qqfxj45s_30c1whfw6fbm0000gr/T/opencode/rb-wt-win` |
| Base | tag `v0.1.0`, commit `0db9927` |
| Machine | macOS, Apple Silicon (`rustc 1.87.0`, Homebrew); no Windows host available |
| Toolchain here | Python 3.14.2, PyInstaller 6.22.3, PyMuPDF 1.27.2.3, FastAPI 0.156.1, uvicorn 0.40.0, `tauri-cli` 2.12.6, `actionlint` 1.7.10, `shellcheck` 0.11.0 |

## 1. The macOS build was re-run and works

`build-app.sh` was run end to end on this machine, from the worktree, with no environment overrides.

- `build-sidecar.sh` — run twice, 35 s each. Wrote
  `RealBook-App/src-tauri/binaries/realbook-server-aarch64-apple-darwin`, 40,962,032 bytes then
  40,958,832 bytes.
- `build-app.sh` — ran `tauri build` and produced the same artifacts at the same paths as before:

  ```
  bundle/macos/RealBook Navigator.app                      44.07 MiB
  bundle/dmg/RealBook Navigator_0.1.0_aarch64.dmg          41.60 MiB (43,625,530 bytes)
  ```

- The `.app` payload is `Contents/MacOS/realbook-navigator` (5,105,584 bytes, the Rust shell) and
  `Contents/MacOS/realbook-server` (40,958,832 bytes — Tauri renames the external binary, dropping
  the triple suffix, as `externalBin` does).
- The `.dmg` was mounted with `hdiutil` and contains `RealBook Navigator.app` (same two binaries),
  the `Applications` symlink and `.VolumeIcon.icns` — the standard Tauri disk-image layout. Ejected
  cleanly.
- **The bundled sidecar was executed from inside the `.app`** with an isolated `REALBOOK_HOME`, and
  it served real responses: `GET /` 200 (211,937 bytes), `/api/index` 200, `/api/coach/tools` 200
  (20,080 bytes, the coach tool list), `/api/fingering` 200, `/api/jam` 200, `/api/plan` 200,
  `/api/coach/status` 200. `/api/tracks` returns 422, which is FastAPI rejecting a missing required
  parameter, not a failure.
- The sidecar guard in `build-app.sh` was exercised: the second `build-app.sh` run found the existing
  sidecar and went straight to `cargo build`, printing no "no sidecar for … yet" line.

### The size difference from the previously verified build, explained

The pre-existing artifacts in the main tree are 45.25 MiB / 42.76 MiB; the fresh ones are
44.07 MiB / 41.60 MiB. The delta is **1.18 MiB**, and it is entirely inside the sidecar
(42,197,376 → 40,958,832 bytes). This was chased to its cause rather than assumed:

- Both binaries were listed with `pyi-archive_viewer -l` and the two listings diffed. Entry **names**
  match except that the new build has six more: `static/branding/apple-touch-icon.png`,
  `favicon.ico`, `favicon.svg`, `icon-192.png`, `icon-512.png`, `maskable-512.png`.
- The only entries whose **sizes** changed materially are in the app's own asset tree:
  `static/branding/logo-512.png` is 1,243,875 bytes in the old binary and 18,010 bytes in the new
  one; `logo-180.png` is 47,691 and 5,828. Current sizes on disk confirm the small ones.
- `diff -r` shows the worktree's `static/` and the main tree's `static/` are now identical, and
  `server.py` and `coach/` are identical too.

So the pre-existing binary was frozen from a tree state that predates the Night Horn branding
update — it is not a baseline this change can be measured against. Nothing in the delta comes from
the changed scripts.

Note also that a PyInstaller one-file build is **not byte-reproducible here**: two consecutive runs
of the same script produced 40,962,032 and 40,958,832 bytes with different SHA-256 sums. That is why
the macOS non-regression argument is made structurally in section 2, not by comparing hashes.

## 2. The macOS path is provably unchanged

Three independent checks, all mechanical:

1. **The PyInstaller argument list is identical.** Taking the pre-change script from
   `git show HEAD:RealBook-App/src-tauri/scripts/build-sidecar.sh` and the new one, and unwrapping
   the new `$(native "…")` wrappers — which on macOS is exactly the identity, since
   `native() { printf '%s' "$1"; }` — the two 36-line argument lists compare equal. The only
   macOS-relevant edits to the invocation are those wrappers; every other new branch is keyed on
   `IS_WINDOWS`, which is `0` on Darwin.
2. **The resolved paths are identical.** The scripts now derive `APP` and `LIB` from their own
   location. Evaluating that derivation against the main tree's layout gives
   `REPO=/Users/jjohnson/Jazz`, `APP=/Users/jjohnson/Jazz/RealBook-App`,
   `LIB=/Users/jjohnson/Jazz/Library` — character for character what was hard-coded before.
   Verified from three different working directories, including the relative invocation
   `src-tauri/scripts/build-sidecar.sh` that `build-app.sh` uses.
3. **The output file name is identical.** `EXE` is empty on Darwin, so the packaged name is
   `realbook-server-$TRIPLE` as before; the run above wrote
   `realbook-server-aarch64-apple-darwin` with no `.exe`.

`tauri.conf.json` is byte-identical to its committed version, so macOS still bundles
`["app", "dmg"]` from the base config; `tauri.windows.conf.json` is a separate file that Tauri only
merges on Windows.

## 3. The secret scan

- **macOS branch, over the freshly built bundle.** Read 2 non-empty key values from the LaunchAgent
  plist, found 0 live-key matches, 0 `sk-` matches and 0 `keys.json`/`.env` files, and exited 0.
  No value is ever printed.
- **The non-macOS branch was exercised**, by putting a shim `uname` (printing
  `MINGW64_NT-10.0-20348`) first on `PATH` so the script takes its Windows path on this machine:
  - With no plist and no key variables: it printed `ABORT: no key values were available - the scan
    would be meaningless` and exited **2** — it refuses to report a clean bundle it could not check,
    which is the pre-existing behaviour.
  - With a key value supplied through `OPENAI_API_KEY`: it read it as
    "key values read from the environment", found the fixture file containing that value, printed
    **only the file's path**, and exited **1**.
  - The value appears **0** times in the scan output.

## 4. What was linted and parsed

- `actionlint` 1.7.10 over `.github/workflows/release.yml`: clean, exit 0. `shellcheck` was on
  `PATH`, so `actionlint` also linted every `run:` script. That check is not vacuous — pointed at a
  throwaway workflow containing a deliberate `SC2086`, it reported it — so the clean run means
  something.
- `actionlint` caught one real defect during development: `RB_VENV: ${{ runner.temp }}/rb-venv` in a
  job-level `env:` is invalid, because the `runner` context is not available there. The venv path is
  now computed inside the step with `mktemp -d` and exported through `$GITHUB_ENV`.
- `shellcheck -S style` over all three scripts: clean, exit 0.
- `/bin/bash -n` (bash 3.2, the macOS system bash) over all three scripts: clean.
- The workflow parsed as YAML and its resolved structure printed and checked: `on.push.tags = ["v*"]`
  plus `workflow_dispatch`; `permissions.contents = write`; `fail-fast: false`; matrix entries
  `{macos, macos-latest}` and `{windows, windows-latest}`; ten ordered steps; `shell: bash` on all
  four script steps; no `--bundles` flag; both release steps guarded by
  `startsWith(github.ref, 'refs/tags/')` and a `runner.os` test.
- `tauri.conf.json` and `tauri.windows.conf.json` both parse as JSON.

A second defect was found by reading rather than by any test: `exit 1` inside the original
`native() { … }` guard only ended the subshell that `$(native …)` creates, so a missing `cygpath`
would have silently produced an empty argument instead of failing. The `cygpath` check now runs at
the top level and the wrapper became a one-line definition per platform.

## 5. What is NOT verified

**The Windows build has never been run. Neither has the workflow.** There is no Windows host here and
no workflow dispatch was possible (see section 6). Everything the Windows path depends on was checked
against a primary source instead, and this section is the list of what that does and does not prove.

| Windows-path claim | Status | Evidence |
|---|---|---|
| The sidecar must be `realbook-server-x86_64-pc-windows-msvc.exe` — `.exe` **after** the triple | ✅ verified | Tauri's "Embedding External Binaries" page: `sidecar-${targetTriple}${extension}` with `extension = '.exe'` on `win32`, and `-$TARGET_TRIPLE` naming |
| `rustc --print host-tuple` gives the host triple and needs Rust ≥ 1.84 | ✅ verified | The same page; and `rustc --print host-tuple` → `aarch64-apple-darwin` on Rust 1.87.0 here |
| `msi` and `nsis` are valid `bundle.targets` values, and NSIS produces `-setup.exe` | ✅ verified | `schema.tauri.app/config/2`'s `BundleType` enum (`msi`: "The Microsoft Installer bundle (.msi)", `nsis`: "The NSIS bundle (.exe)") and Tauri's Windows Installer page |
| `tauri.windows.conf.json` is merged automatically, and arrays are replaced whole | ✅ verified | Tauri's Configuration Files page (platform-specific files, JSON Merge Patch / RFC 7396, "arrays are replaced as a whole") and the CLI's own `--config` help text |
| PyInstaller's venv scripts live in `Scripts` on Windows, and one-file output is `…\realbook-server.exe` | ✅ verified | PyInstaller's manual, "Supporting Multiple Python Environments" |
| `--add-data` still accepts a `:` separator on Windows | ✅ verified | The installed PyInstaller 6.22.3 source: `SourceDestAction` splits on `(^\w:[/\\])\|[:\;]` and discards the drive-letter match |
| `-C strip` (from `strip = true`) is not an error on MSVC | ✅ verified | The rustc book, `strip`: `symbols` is "stripped as well, **depending on platform support**", and it notes only that MSVC `.pdb` output was affected before 1.79 |
| Python 3.14.2 is installable on `macos-latest` and `windows-latest` | ✅ verified | `actions/python-versions` `versions-manifest.json` lists `3.14.2` for `darwin` and `win32` |
| PyMuPDF 1.27.2.3 installs on Windows/CPython 3.14 | ✅ verified | PyPI release files include `pymupdf-1.27.2.3-cp310-abi3-win_amd64.whl` (stable ABI, covers 3.10+) |
| `@tauri-apps/cli@2.12.6` provides a `tauri` executable and a Windows build | ✅ verified | The npm registry: `bin: {tauri: tauri.js}` and `optionalDependencies` includes `@tauri-apps/cli-win32-x64-msvc` |
| `dtolnay/rust-toolchain@1.87.0` pins Rust 1.87.0 | ✅ verified | The action's README ("`dtolnay/rust-toolchain@1.89.0` pulls in 1.89.0") and `refs/heads/1.87.0` existing in that repo |
| The action majors used exist | ✅ verified | `refs/tags/v7` for `actions/checkout` and `actions/setup-python` and `actions/upload-artifact`, `refs/tags/v3` for `softprops/action-gh-release`; their `action.yml` inputs were read and the inputs used here all exist |
| Git Bash's path translation cannot corrupt the PyInstaller arguments | ⚠️ **reasoned, not run** | Paths are handed over already in Windows form via `cygpath -m`, so the translation has nothing to rewrite; and the `:` separator is accepted either verbatim or after conversion to `;`. Untested because it needs a Windows host |
| `chmod +x` on the sidecar exits 0 under Git Bash on Windows | ⚠️ **not run** | Expected; if it failed, `set -e` would end the build loudly rather than corrupt an artifact |
| `npm install --global` needs no elevation on `windows-latest` | ⚠️ **not run** | The standard GitHub-hosted pattern, and the Windows runner's Node prefix is writable by the runner user |
| MSI builds on `windows-latest` (the VBSCRIPT optional feature is on) | ⚠️ **not run** | Tauri documents it as "enabled by default on most Windows installations"; the documented symptom if it is missing is `failed to run light.exe` |
| The workflow's steps succeed on either runner | ❌ **not verified at all** | The workflow has never been dispatched or pushed. This is the single largest gap |

Also unverified:

- **The packaged Windows application actually runs.** Building the installer is not the same as the
  app starting. The sidecar's first-run book import on Windows, the `%APPDATA%\RealBook Navigator`
  data root and the window itself are all untested. `server.py`'s `_app_data()` already has the
  `os.name == "nt"` branch, but it has not been exercised.
- **Signing of any kind.** No code signing, no notarization, no Windows Authenticode. Both installers
  are unsigned, as they were before this change.

## 6. Repository findings (the brief expected no remote)

The brief stated the repository has no GitHub remote. **That is not the case.** Reported as found:

```
origin  https://github.com/Justinandjohnson/realbook-navigator.git (fetch)
origin  https://github.com/Justinandjohnson/realbook-navigator.git (push)
```

`gh auth status` shows a valid session:

```
github.com
  ✓ Logged in to github.com account Justinandjohnson (keyring)
  - Token scopes: 'gist', 'read:org', 'repo', 'workflow'
  X Failed to log in to github.com account Jaycodestoo (default) — the token in default is invalid
```

So the workflow has a real home, `contents: write` is obtainable, and a pushed `v*` tag would publish
a release. Two consequences worth stating plainly:

- **Nothing was pushed, tagged or dispatched.** No branch, tag or remote ref was created or changed.
- The `Jaycodestoo` account in the credential store has an invalid token. It is not the active
  account and did not affect anything here, but it will keep reporting as a failure.

## 7. Branch hygiene

`git status --short` in the worktree shows only intended changes: the three modified scripts, and the
new `.github/`, `RealBook-App/src-tauri/tauri.windows.conf.json` and
`openspec/changes/windows-release/`. No `target/`, `binaries/`, bundle or `RealBook-App/build/` path
is tracked. `.gitignore` gained one line, `RealBook-App/build/`, because `build-sidecar.sh` creates
that PyInstaller work/dist directory without it being ignored — an untracked hazard rather than a
change to any build behaviour.

`openspec validate windows-release --strict` passes.
