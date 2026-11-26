---
name: realbook-build
description: Build the RealBook Navigator desktop application locally — the PyInstaller sidecar, then the Tauri application and disk image. Use when asked to build the app, the bundle, the .app, the .dmg, or the sidecar, or when a change to the server or the page needs a fresh packaged build.
license: MIT
metadata:
  author: realbook
  version: "1.0"
---

# RealBook Navigator — the build

Two scripts, both real and both already in the repository. Neither hosted runner
nor cross-compilation is involved: PyInstaller and Tauri both build for the
machine they run on, so this is the macOS build.

## 1. The sidecar (the FastAPI service, frozen)

`RealBook-App/src-tauri/scripts/build-sidecar.sh`

- It runs PyInstaller from a **clean virtualenv**, named by `RB_VENV` (the
  default is `/private/var/folders/yw/tx9qqfxj45s_30c1whfw6fbm0000gr/T/opencode/rb-build/venv-clean`).
  The venv must be able to `import fitz, fastapi, uvicorn, numpy, onnxruntime`;
  the script refuses with a plain message if it cannot.
- `numpy` and `onnxruntime` are for the solo transcriber (Spotify's Basic
  Pitch); nothing else is added to that environment.
- Output: `RealBook-App/src-tauri/binaries/realbook-server-<triple>`
  (`<triple>` from `rustc --print host-tuple`), which Tauri embeds via
  `bundle.externalBin`.

## 2. The application and the disk image

`RealBook-App/src-tauri/scripts/build-app.sh`

- It builds the sidecar first **only if it is missing** — it does not rebuild a
  stale one.
- Then `tauri build` from `RealBook-App/src-tauri`, producing
  `src-tauri/target/release/bundle/macos/RealBook Navigator.app` and
  `src-tauri/target/release/bundle/dmg/RealBook Navigator_<version>_aarch64.dmg`.
- The version comes from `RealBook-App/src-tauri/tauri.conf.json`; bump it there
  before a release build so the disk image is named for the new version.

## The trap: a stale sidecar ships old code

The bundle embeds **the sidecar that is already on disk**. If `server.py`,
`static/`, `coach/`, `solo/`, `band/`, `songbook/`, `chartexport/`,
`Library/fingerings/`, `requirements.txt` or `build-sidecar.sh` is newer than
`src-tauri/binaries/realbook-server-<triple>`, a plain `build-app.sh` run
publishes the previous release's code inside the new application. This has
happened once (`/static/band-render.js` 404, the resolved grid route 422, a 6/8
arrangement 400, all from a build that looked clean). `release.sh` guards
against it by comparing mtimes; if you build by hand, rebuild the sidecar first
when any of those paths changed.

## While testing

Serve a spare port and kill by PID. **Never run `pkill -f server.py`** — that
kills the live launch agent on port 8900.
