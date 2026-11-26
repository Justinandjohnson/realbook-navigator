---
name: realbook-windows-build
description: Build the RealBook Navigator Windows installers by hand on a Windows machine. Use when asked for a Windows build or installer, or when a release has to include Windows — it cannot be cross-built from macOS and has never been run.
license: MIT
metadata:
  author: realbook
  version: "1.0"
---

# RealBook Navigator — the Windows build (manual)

**This has never been run.** No Windows machine has built this project. Treat
everything below as the documented procedure, not as a verified result, and say
as much when reporting a Windows build.

## Why it is manual

PyInstaller and Tauri both build only for the machine they run on —
PyInstaller's own manual says to install it on each platform and bundle
separately. The GitHub Actions matrix that used to do it was removed (this
account's hosted runner minutes are refused, so no job ever started), so there
is no CI. The macOS release says so plainly and ships no Windows installer.

## Run this on the Windows machine

In Git Bash, from the repository root. The pinned versions are the ones the
macOS build works with and that `openspec/changes/windows-release/design.md`
records (its §D6 is the authority if a version ever moves):

| Tool | Pin |
|---|---|
| Python | 3.14.2 |
| Rust | 1.87.0 |
| Tauri CLI (npm global) | `@tauri-apps/cli@2.12.6` |
| PyInstaller | 6.22.3 |
| PyMuPDF | 1.27.2.3 (the `cp310-abi3-win_amd64` wheel covers 3.10+) |
| FastAPI / uvicorn | 0.156.1 / 0.40.0 |

```sh
# 1. the clean venv the sidecar script expects
python -m venv "$RB_VENV"
"$RB_VENV/Scripts/python.exe" -m pip install \
  pyinstaller==6.22.3 pymupdf==1.27.2.3 fastapi==0.156.1 uvicorn==0.40.0 \
  numpy onnxruntime

# 2. the sidecar, then the application
export RB_VENV
RealBook-App/src-tauri/scripts/build-sidecar.sh
RealBook-App/src-tauri/scripts/build-app.sh

# 3. the secret scan (no plist on Windows — the keys come from the environment)
RealBook-App/src-tauri/scripts/scan-for-secrets.sh \
  RealBook-App/src-tauri/target/release/bundle
```

Both scripts already handle Windows: `build-sidecar.sh` runs under Git Bash and
converts the paths it hands PyInstaller with `cygpath -m` (the `--add-data
SRC:DEST` separator stays `:` on every platform — PyInstaller 6.22.3 accepts
it), and it picks up `Scripts/python.exe` and writes
`realbook-server-x86_64-pc-windows-msvc.exe`. `build-app.sh` produces the `.msi`
and the NSIS `-setup.exe`, because
`RealBook-App/src-tauri/tauri.windows.conf.json` sets
`bundle.targets` to `["msi", "nsis"]`.

## Reporting it honestly

State that the build was run on Windows, on which toolchain, and what the
artifacts were — or that it has not been run. Never imply a Windows installer
exists because the repository can build one.
