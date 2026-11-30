# Proposal

## Why

A player who installs the app and opens it gets a working library and a dead
microphone: the voice dock says *"Voice needs an OpenAI key on the server."* and
there is no way in the app to give it one. The key can only arrive from an
environment variable or a `keys.json` on disk, which a person who did not build
the app will never do. So the coach — the whole point of the app — is
unreachable for anyone but its author.

The same person also opens the app into a 1280x830 window on a 27-inch screen and
has to resize it before the chart, the reference pane and the grid fit together.

Two fixes, both about the first minute of use:

- **Use the credentials already on this Mac.** This Mac keeps its keys in the
  launch agent's plist. The app should read them itself — the player never pastes
  anything — and the settings screen becomes the override for a machine that has
  none.
- **Open at full size.** The window should start maximised, with a sensible
  minimum so the panes still lay out.

## What Changes

- `server.py`'s `_load_keys()` gains a launch-agent source, consulted after the
  keys files so a pasted key still wins. Each key's origin is recorded so the
  app can say where it came from.
- `GET /api/settings` reports, per key, whether it is present, how long it is,
  where it came from and a masked hint — never the value.
- `POST /api/settings/keys` writes a pasted key into the app's private
  `keys.json` (mode 0600), sets it in this process's environment so voice and the
  ear work with no restart, and refuses anything that is plainly not a key with
  one plain sentence.
- `static/index.html` gains a settings button in the top bar (visible on every
  tab, with or without a chart open) and a settings overlay, in the shape of the
  existing map overlay: two password fields, a Save, and a status list naming
  each key's source.
- `src-tauri/tauri.conf.json`'s one window becomes maximised (1440x920, minimum
  960x640) so the installed app opens full size.
- `test_app.py` gains checks for the source of each key, the masking, the
  refusals, the write to a private file, and the window's size.

## Capabilities

### New Capabilities

- `settings-and-window`: the app can be given its API keys from inside itself,
  it uses keys already present on the machine automatically, it tells the player
  where each key came from without ever showing one, and it opens at full size.

### Modified Capabilities

None. `openspec/specs/` holds no archived capability yet, so this delta adds a
new capability rather than modifying one.

## Impact

- Modified: `RealBook-App/server.py`, `RealBook-App/static/index.html`,
  `RealBook-App/src-tauri/tauri.conf.json`, `RealBook-App/test_app.py`.
- Added: `openspec/changes/settings-and-window/**`.
- Dependencies: none added. `plistlib` is in the standard library.
- Unchanged: the key lookup order for the keys files (env, then beside
  `server.py`, then the app data directory), every route's behaviour, the
  catalog, and the release method.
- A secret is never returned to a client, never logged, and never committed: the
  saved file lives in the app data directory and is written with mode 0600.
