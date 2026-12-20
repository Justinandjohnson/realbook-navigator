---
name: realbook-mobile
description: Build and run the iOS (and, when the toolchain exists, Android) version of RealBook Navigator — a Tauri shell that loads the live server. Use when asked to build for a phone, run on a simulator, install on an iPhone, or when someone proposes xtool, Capacitor, Cordova or a native rewrite for mobile.
license: MIT
metadata:
  author: realbook
  version: "1.0"
---

# RealBook Navigator — on a phone

The mobile app is **the same Tauri app, pointed at the live server**. It is not
a rewrite and it is not a web wrapper: it is a real Xcode-built `.app` with the
Rust shell, and the only thing that differs is where the UI comes from.

## Why the phone talks to the server instead of carrying it

The desktop bundle embeds `binaries/realbook-server-<triple>` — a 234 MB
PyInstaller Mach-O. **PyInstaller cannot make an iOS or Android binary.**
Its own documentation, "Supporting Multiple Operating Systems": "you must
install PyInstaller on each platform and bundle your app separately on each",
and `--target-architecture` accepts only `x86_64`, `arm64`, `universal2`.
There is no phone output at all. So the server stays on the Mac and the phone
reaches it over https.

That costs nothing in code because **every request in `static/index.html` is a
relative `/api/...` path** — same origin, so no rewrite and no CORS.

## Why not xtool

`xtool` builds a **Swift package** into an iOS app, and does iOS only — its CLI
has no Android target. This project is Rust plus a Python sidecar, so xtool has
nothing to build. On macOS, where Xcode is already installed, it adds nothing
either. Do not reach for it again; the answer has not changed.

## The files that make it work

| File | What it does |
|---|---|
| `src-tauri/tauri.ios.conf.json` | `frontendDist: "https://realbook.lyokoandco.com"`, `externalBin: []`, `targets: []`, `developmentTeam: "5B3C6B525H"`, `minimumSystemVersion: "16.0"`, window 430x932 |
| `src-tauri/tauri.android.conf.json` | the same, without the Apple keys |
| `src-tauri/Info.ios.plist` | `NSMicrophoneUsageDescription` — without it iOS silently denies the mic |
| `src-tauri/src/lib.rs` | `run()` with `#[cfg_attr(mobile, tauri::mobile_entry_point)]`; desktop path unchanged, mobile path only shows the window |
| `src-tauri/src/main.rs` | 8 lines, calls the lib |
| `src-tauri/scripts/build-mobile.sh` | `ios` / `ios-sim` / `android` |

`package.json` at `RealBook-App/` exists **only** because Xcode's `Build Rust
Code` phase runs `npm run -- tauri ios xcode-script`. Without it that phase
fails with `npm error Missing script: "tauri"`.

## Build and run on the simulator

```sh
RealBook-App/src-tauri/scripts/build-mobile.sh ios-sim
xcrun simctl install booted "/Users/jjohnson/Jazz/RealBook-App/src-tauri/gen/apple/build/arm64-sim/RealBook Navigator.app"
xcrun simctl launch booted com.jjohnson.realbook
xcrun simctl io booted screenshot /tmp/rb-ios.png
```

That is the whole loop, and it has been run end to end: a 67 MB app, installed
and launched clean on an iPhone 17 Pro simulator (iOS 26.2), showing 1517 tunes
read from the live server.

For a device build, `build-mobile.sh ios` (needs a signing team; `5B3C6B525H`
is the one that works).

## The five failures, and what each one really was

Recorded because every one of them looks like something else.

1. **`bundle.iOS.infoPlist` as an object → schema error "is not of types null,
   string".** It takes a *path*. The keys belong in `Info.ios.plist`, which
   Tauri auto-detects next to the config.
2. **`npm error Missing script: "tauri"`.** There was no `package.json` in the
   repo at all — this had never been an npm project. Xcode's Rust phase still
   shells out to `npm run tauri`.
3. **`no library targets found in package realbook-navigator`.** Needs
   `[lib] name = "realbook_navigator_lib"` with
   `crate-type = ["staticlib", "cdylib", "rlib"]`, and the code moved from
   `main.rs` into `lib.rs`.
4. **`error[E0463]: can't find crate for std` for `aarch64-apple-ios-sim`.**
   Not a missing target — a **wrong toolchain**. `rustc` on PATH is Homebrew's
   1.87 (`/opt/homebrew/bin/rustc`) which has no iOS std; rustup's 1.96 at
   `~/.cargo/bin` has all three iOS targets. `build-mobile.sh` prepends
   `$HOME/.cargo/bin` to PATH. Check with `rustup target list --installed`.
5. **`Library ... does not include required runtime symbols ... missing the
   tauri::mobile_entry_point macro`.** `run()` needs
   `#[cfg_attr(mobile, tauri::mobile_entry_point)]`.

Two more worth knowing:

- The Xcode project is generated, so **`gen/` is gitignored** (358 MB). Changing
  `minimumSystemVersion` or the team does nothing until `tauri ios init` is run
  again; until then the link warns "built for newer 'iOS-simulator' version
  (16.0) than being linked (15.0)".
- `frontendDist` as a remote URL is supported and loads over https only — ATS
  blocks cleartext. Mobile external-URL loading was fixed in Tauri 2.7.0; this
  app is on 2.11.1.

## Microphone

It already works, with no app code: Tauri 2.11.1 → tauri-runtime-wry 2.11.1 →
wry 0.55, whose `WryWebViewUIDelegate` implements
`webView:requestMediaCapturePermissionForOrigin:initiatedByFrame:type:decisionHandler:`
and grants. `on_permission_request` only exists from Tauri 2.12.0, so do not
look for it. The one required thing is `NSMicrophoneUsageDescription` in
`Info.ios.plist`.

## Android — parked, and exactly what it needs

Nothing is coded against Android, but the machine is not ready for it. As of
the last check it had **no NDK, no `cmdline-tools`/`sdkmanager`, no Android
Rust targets, and `java` on PATH was Java 8** (Gradle needs 17+; Android
Studio's bundled JDK 21 at `/Applications/Android Studio.app/Contents/jbr/Contents/Home`
solves that one).

To finish it:

1. Install `cmdline-tools` and an NDK through `sdkmanager`, set `ANDROID_HOME`
   and `NDK_HOME`.
2. `rustup target add aarch64-linux-android armv7-linux-androideabi i686-linux-android x86_64-linux-android`.
3. `npx tauri android init`, then add `RECORD_AUDIO`, `MODIFY_AUDIO_SETTINGS`
   and `CAMERA` to `gen/android/app/src/main/AndroidManifest.xml` — without
   them the mic is denied with no prompt.
4. `build-mobile.sh android`.

Known upstream bug: wry #1917, a single-listener slot that can leave a second
`getUserMedia` call hanging.

## What is not done

No physical-device install, no TestFlight, no App Store submission, and no
GitHub Actions workflow. The shell also shows the page's "Add to Home Screen"
button, which makes no sense inside a native app; hiding it means a change to
`static/index.html` and therefore a release.
