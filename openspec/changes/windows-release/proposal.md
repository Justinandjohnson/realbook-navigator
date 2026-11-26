# Proposal

## Why

The desktop bundle exists for macOS only. A Windows installer cannot be produced here: PyInstaller
and Tauri both refuse to cross-compile, so a Windows sidecar has to be frozen on Windows and the
Tauri bundle has to be assembled on Windows. Nothing in the repository produces one — and the three
build scripts each hard-code `/Users/jjohnson/Jazz/...`, so they cannot run on a CI checkout at a
different path. The result is that the "macOS and Windows" application the `desktop-app` capability
requires is really a macOS-only application.

## What Changes

- **Add a CI release matrix.** A GitHub Actions workflow builds on `macos-latest` and
  `windows-latest` from one matrix, freezes the sidecar with PyInstaller on each platform, runs
  `tauri build` on each platform, and uploads the installers — `.dmg` and `.app` on macOS, `.msi` and
  NSIS `-setup.exe` on Windows — as workflow artifacts, attaching them to the release on a `v*` tag.
- **Make the three build scripts path-independent.** `build-sidecar.sh`, `build-app.sh` and
  `scan-for-secrets.sh` derive the repository root from their own location instead of assuming one
  developer's absolute path. On this macOS checkout the derived paths are the same paths as before,
  so the macOS recipe is unchanged.
- **Handle the Windows platform honestly.** The sidecar gets the name and `.exe` extension Tauri
  requires (`realbook-server-x86_64-pc-windows-msvc.exe`), the Python interpreter is taken from the
  Windows venv layout (`Scripts/python.exe`), paths handed to the native PyInstaller process are
  converted with `cygpath` so MSYS translation cannot alter them, and the secret scan reads its key
  values from the environment where there is no LaunchAgent plist to read.
- **Give Windows its own bundle targets.** `bundle.targets` in `tauri.conf.json` is `["app", "dmg"]`,
  which are macOS-only. A platform-specific `tauri.windows.conf.json` replaces the list with
  `["msi", "nsis"]` on Windows only; the base configuration is not touched.
- **NOT BREAKING.** macOS keeps the same scripts, the same paths, the same bundle targets and the
  same output. Nothing is removed.

## Capabilities

### New Capabilities

- `release-pipeline`: how a tagged release is built on each platform's own machine and what it
  publishes — the per-platform sidecar naming, the per-platform installer set, the recipe's
  independence from any one checkout path, and the secret scan that gates publication.

### Modified Capabilities

None. The `desktop-app` capability (still unarchived in `openspec/changes/practice-suite`) already
requires a macOS and a Windows application and already requires that no credentials ship inside it;
this change adds no new desktop behaviour and changes no existing requirement. It makes the
*delivery* of that Windows application possible, which is a separate capability.

## Impact

- **Added**: `.github/workflows/release.yml`, `RealBook-App/src-tauri/tauri.windows.conf.json`,
  `openspec/changes/windows-release/VERIFICATION.md`.
- **Changed**: `RealBook-App/src-tauri/scripts/build-sidecar.sh`,
  `RealBook-App/src-tauri/scripts/build-app.sh`,
  `RealBook-App/src-tauri/scripts/scan-for-secrets.sh`.
- **Unchanged**: `RealBook-App/src-tauri/tauri.conf.json`, `src/main.rs`, `Cargo.toml`,
  `server.py`, the SPA, and every macOS build path.
- **Dependencies**: the release job needs a Python 3.14 toolchain, a Rust 1.87 toolchain, the Tauri
  CLI 2.12.6, and Node only to install that CLI. `windows-latest` supplies the MSVC toolchain and
  WebView2; MSI additionally needs the Windows VBSCRIPT optional feature, which that runner has.
- **Repository**: the release job publishes to the existing remote,
  `github.com/Justinandjohnson/realbook-navigator`. It creates no tag and pushes nothing on its own;
  it acts on a tag that is pushed.
