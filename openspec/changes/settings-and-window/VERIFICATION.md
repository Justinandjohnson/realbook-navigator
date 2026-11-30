# Verification report — change `settings-and-window`

## 1. Platform

macOS on Apple silicon, Python `/opt/homebrew/bin/python3`, the live launch agent
`com.jjohnson.realbook` on port 8900 with `REALBOOK_HOME=/Users/jjohnson/Jazz`, and
the installed `/Applications/RealBook Navigator.app`. Nothing was run on Windows,
Linux, or inside the packaged app after the rebuild (the packaged sidecar was
smoked, and the window config was read back, but the native window was not opened).

## 2. What this change is

The coach needs an API key, and there was no way to give it one from the app: the
key had to arrive from an environment variable or a `keys.json` a developer drops
on disk. So an installed copy showed a working library and a dock that said
*"Voice needs an OpenAI key on the server."*

Two fixes: the app now finds the keys already on this Mac (its launch agent's
plist), and it offers a settings screen to paste one when the machine has none.
The window also opens full size instead of at a modest fixed size.

## 3. What was proved

### The keys a machine already has

| Proof | Result |
|---|---|
| `_keys_from_launch_agent()` with the environment stripped (`env -u OPENAI_API_KEY -u OPENROUTER_API_KEY`) | both keys found; sources reported as `already on this Mac` |
| `GET /api/settings` live on :8900 | `present=True` for OpenAI (164 chars) and OpenRouter (73), source `already on this Mac`, Sentry `not set` |
| The payload size | 906 characters — a description, not a transcript of the keys |

The lookup order is unchanged for the files (environment, beside the program, the
app data file, the legacy directory) and the plist is consulted last, so a pasted
key or an explicit environment always wins. `KEY_SOURCES` records each origin.

### A key is described, never returned

`GET /api/settings` reports, per key, the field, the variable name, whether it is
present, its length, its source, a detail naming the precise origin, and a hint
of the form `sk-…32IA` (three leading characters and the last four, and only when
the value is longer than twelve characters). The suite asserts that the first
twelve characters of every live key do **not** appear anywhere in that payload.

### Pasting one

| Proof | Result |
|---|---|
| `POST /api/settings/keys` with `{}` | **400** `no key was given - paste one and save again` |
| with `{"openai_api_key": "abc"}` | **400** `OpenAI key does not look like a key - it is only 3 characters` |
| with a plausible dummy (in the unused Sentry field) | **200**, `source` becomes `saved in this app`, and `os.environ` carries it at once — no relaunch |
| the file it writes | `<app data>/keys.json`, mode **0o600** |
| saving one key | the other two stay present with their original source |

The dummy was then removed from the file and the environment and the suite
asserts it is gone, so this machine's real keys are the ones in force. The
settings screen itself was driven in the browser: pasting a three-character value
and pressing Save printed the refusal sentence in the note, and the file was not
written.

### The screen

Browser, `errs: []` at both sizes:

- **1280x800** — the gear (`#sh-settings`) is visible in the top bar at
  x=1113 y=75 with the search tab showing and nothing open; clicking it opens
  `#settings` (`display: block`, `backdropFilter: none` — nothing is blurred or
  dimmed) with the heading *Settings*, **three** key rows naming their source,
  the two password fields (`#set-openai`, `#set-openrouter`), Save and Close, the
  library path and the keys-file path; **Escape** closes it.
- **402x874** — the gear is visible at the right edge (x=399 of a 446-wide
  viewport); the overlay is full width (447), three rows, two fields.

### The window

`src-tauri/tauri.conf.json`'s one window is now `width 1440, height 920,
minWidth 960, minHeight 640, maximized true`. `src-tauri/src/main.rs` only calls
`window.show()`, so the maximised state comes from the config and is not reset.
A suite check holds `maximized is True` and the minimum at 960x640, so a later
edit cannot quietly shrink it.

### The suite

`test_app.py` → **`ALL PASS`**, **0** lines beginning `FAIL`, **63** coach tools.
Nine new checks: the settings answer with the version and three keys, no key
value ever returned, a short value refused naming the field, an empty save
refused in one sentence, a pasted key saved and used at once, the file private to
its owner, one key saved without disturbing the others, the test's dummy removed,
the installed window opens full size.

## 4. What was NOT verified

- **The native window was not opened after the rebuild.** The window config was
  read back from `tauri.conf.json`, and a suite check asserts it, but no one
  looked at the maximised window on screen in this pass. A relaunch of the
  installed app is the only way to see it.
- **No real key was pasted through the screen.** The happy path was proved with a
  dummy in the Sentry field and over HTTP; pasting a genuine OpenAI key through
  the two visible fields would overwrite the machine's working key, so it was not
  done. The refusal path was driven through the screen instead.
- **The packaged sidecar was not re-smoked after this change** (it was smoked for
  the previous release); the checks above ran against the live agent on 8900.
- **No real spoken sentence has still been transcribed and answered** — the dock
  state machine, the no-audio sentence and the reply path are proved, not a
  live microphone take.
- Nothing was run on Windows or Linux, and iOS was never built.

## 5. How to run the checks yourself

```sh
cd /Users/jjohnson/Jazz/RealBook-App
curl -s http://127.0.0.1:8900/api/settings | python3 -m json.tool

export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:REALBOOK_HOME" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
/opt/homebrew/bin/python3 test_app.py        # ALL PASS, 63 coach tools

cd /Users/jjohnson/Jazz && openspec validate settings-and-window --strict
```

The three values are live secrets: export them into the process, never print
them, and never copy one into a file, a commit or a message.
