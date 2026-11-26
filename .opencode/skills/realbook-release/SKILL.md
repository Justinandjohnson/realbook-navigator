---
name: realbook-release
description: Cut a RealBook Navigator release on this machine — gates on the tests and on every change validating, builds the sidecar and the application, scans the bundle for secrets, installs into /Applications, and prints the publish commands. Use when asked to release, ship, publish or cut a version.
license: MIT
metadata:
  author: realbook
  version: "1.0"
---

# RealBook Navigator — the release

**One script, and it is the whole method:**
`RealBook-App/src-tauri/scripts/release.sh`

Run it. Do not restate its steps as hand instructions and do not reimplement any
part of it — there is exactly one release method in this project, and a second
one written by hand is how a release drifts from the one that produced the
releases before it.

```sh
cd /Users/jjohnson/Jazz
RealBook-App/src-tauri/scripts/release.sh
```

## What it does, in its own order

1. **Gate — the tests.** Reads `REALBOOK_HOME`, `OPENAI_API_KEY` and
   `OPENROUTER_API_KEY` from `~/Library/LaunchAgents/com.jjohnson.realbook.plist`
   and requires `test_app.py` to print `ALL PASS`. It stops, naming the missing
   value, if the launch agent cannot supply the environment.
2. **Gate — the specs.** Every directory under `openspec/changes/` must pass
   `openspec validate <change> --strict`. It stops, naming the change that
   failed.
3. **Build.** Rebuilds the sidecar when it is missing **or when any source it
   freezes is newer than the binary**, then builds the application and the disk
   image.
4. **Scan.** Runs `scan-for-secrets.sh` over the built bundle, its embedded
   sidecar and the bundle tree, and stops on any hit.
5. **Install.** Copies the application into `/Applications/RealBook Navigator.app`.
6. **Print.** Prints the three commands that publish, the artifact paths, and
   the platform limit — and **does not run them**.

## What it deliberately does not do

- **It never pushes and never tags.** The publish commands are printed for you
  to run after reading the output. `git push origin master`,
  `git tag -a v<version> -m "RealBook Navigator v<version>"`,
  `git push origin v<version>`.
- **It builds macOS only.** No hosted runner builds Windows, so a release
  carries the macOS application and disk image and no Windows installer. The
  Windows build is a separate manual step — see the `realbook-windows-build`
  skill.

Bump the version in `RealBook-App/src-tauri/tauri.conf.json` before the run; the
disk image is named from it.

The two gates are also runnable on their own — see the `realbook-checks` skill.
