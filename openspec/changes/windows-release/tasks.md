# Tasks

## 1. Windows bundle configuration

- [ ] 1.1 Add `RealBook-App/src-tauri/tauri.windows.conf.json` setting
      `"bundle": { "targets": ["msi", "nsis"] }`; verify with
      `python3 -c "import json;json.load(open('RealBook-App/src-tauri/tauri.windows.conf.json'))"`
      and by confirming `tauri.conf.json` still reads `["app", "dmg"]` (bytes unchanged)
- [ ] 1.2 Confirm against the Tauri config schema that `msi` and `nsis` are valid `BundleType`
      values, and record in `design.md` D2 that the platform file is merged automatically; verify
      the schema claim by resolving both target names against `schema.tauri.app/config/2`'s
      `BundleType` definition

## 2. Portable sidecar build (`build-sidecar.sh`)

- [ ] 2.1 Derive the repository root from the script's own location and set `APP` / `LIB` from it,
      keeping the `REALBOOK_LIBRARY_SRC` override; verify on this macOS checkout that the resolved
      values are exactly `/Users/jjohnson/Jazz/RealBook-App` and `/Users/jjohnson/Jazz/Library`
      (print them and diff against the previous hard-coded strings)
- [ ] 2.2 Select the venv interpreter by platform (`$VENV/Scripts/python.exe` on Windows,
      `$VENV/bin/python` elsewhere) and keep the existing clean "no usable venv python" failure;
      verify by running the script here and confirming it still finds the venv python
- [ ] 2.3 Add the `.exe` extension to the packaged sidecar name on Windows only, so the output is
      `realbook-server-<triple>.exe` there and `realbook-server-<triple>` here; verify the macOS run
      still writes `binaries/realbook-server-aarch64-apple-darwin` with no `.exe`
- [ ] 2.4 Convert the paths handed to the native PyInstaller process with `cygpath -m` on Windows
      (with a clean error when `cygpath` is absent) and leave the `--add-data` colon separator
      unchanged; verify from the installed PyInstaller 6.22.3 source that `SourceDestAction` accepts
      `:` on Windows, and verify the macOS run's arguments are unchanged
- [ ] 2.5 Run the script end to end on macOS and confirm it produces a working sidecar at the same
      path as before; verify by `ls -lh` on the output and by starting the produced binary and
      reading its HTTP response

## 3. Portable app build (`build-app.sh`)

- [ ] 3.1 Derive `APP` from the script's own location, as in 2.1; verify the resolved path on this
      checkout is `/Users/jjohnson/Jazz/RealBook-App`
- [ ] 3.2 Make the "no sidecar yet" guard look for the same `<triple>` + `.exe` name the sidecar
      script writes; verify here that the guard finds the existing
      `realbook-server-aarch64-apple-darwin` and therefore does not rebuild it
- [ ] 3.3 Leave the `tauri build` invocation and the bundle listing untouched, so the macOS bundle
      targets still come from `tauri.conf.json`; verify by `git diff` showing no change to that
      call and by running the script on macOS (task 6.1)

## 4. Portable secret scan (`scan-for-secrets.sh`)

- [ ] 4.1 Replace the unconditional plist read with one explicit branch: the plist on macOS when it
      is readable and `PlistBuddy` exists, otherwise `OPENAI_API_KEY` / `OPENROUTER_API_KEY` from the
      environment; verify by running it on macOS with the plist present and confirming the
      "pattern file holds N non-empty key value(s)" line reports the same key count as before
- [ ] 4.2 Keep the existing single "no key values at all" refusal (`exit 2`) unchanged, and never
      print a value; verify by running the script with no plist and no keys in the environment and
      confirming it aborts with exit code 2 and prints no value
- [ ] 4.3 Run the scan over the existing macOS release bundle and confirm it still reports no key
      hits and exits 0; verify by `echo $?`

## 5. The CI release matrix

- [ ] 5.1 Add `.github/workflows/release.yml` with `on: push: tags: ['v*']` and
      `workflow_dispatch`, `permissions: contents: write`, and a `fail-fast: false` matrix over
      `macos-latest` and `windows-latest`; verify the file parses as YAML and that the matrix names
      both runners
- [ ] 5.2 In the build job, set up Python 3.14, Rust 1.87.0, and Tauri CLI 2.12.6 (Node is used only
      to install the CLI); verify the pins match the versions `design.md` D6 records and that step
      names state what each install is for
- [ ] 5.3 Create the sidecar venv from the exact pinned package set in a runner temp directory,
      export `RB_VENV`, and run `RealBook-App/src-tauri/scripts/build-sidecar.sh`; verify the step
      passes the venv path the script expects and that the script's own clean-venv import check is
      what proves the packages are present
- [ ] 5.4 Run `RealBook-App/src-tauri/scripts/build-app.sh` to produce the installers; verify the
      step does not pass `--bundles` (so the platform config decides) and that a failure in the
      sidecar step stops the build
- [ ] 5.5 Add the secret-scan step, gated on the key secrets being configured, passing off the two
      secrets as environment variables and pointing the scan at
      `RealBook-App/src-tauri/target/release/bundle`; verify the step's log line states plainly when
      the scan is skipped for want of keys
- [ ] 5.6 Upload the bundles as a workflow artifact per matrix entry, and add a separate
      tag-only release step that attaches the `.dmg`, `.app`, `.msi` and `.exe`; verify the release
      step carries `if: startsWith(github.ref, 'refs/tags/')` and that the artifact name is
      matrix-derived so the two platforms cannot collide
- [ ] 5.7 Parse the finished workflow with a YAML parser and check every job's steps for the
      platform facts the scripts depend on (`shell: bash`, `RB_VENV`, no `--bundles`); verify the
      parse succeeds and print the resolved matrix and the ordered step list

## 6. Verification

- [ ] 6.1 Re-run the macOS build via `RealBook-App/src-tauri/scripts/build-app.sh` on this machine
      and confirm the `.app` and `.dmg` are produced under the same
      `src-tauri/target/release/bundle/` paths as before; verify with `ls -lh` on both artifacts
- [ ] 6.2 Confirm the macOS bundle targets are still `["app", "dmg"]` in the effective
      configuration and that `tauri.conf.json` is byte-identical to its committed version; verify
      with `git diff --stat` and `git diff` showing no change to that file
- [ ] 6.3 Write `openspec/changes/windows-release/VERIFICATION.md` recording what was run, on which
      platform, and exactly what is unverified; verify it names the Windows build as unverified and
      names the evidence for each claim that is asserted
- [ ] 6.4 Run `openspec validate windows-release --strict` until it passes, and check the branch is
      clean of build artifacts (`git status --short` shows no `target/`, `binaries/` or bundle paths)
