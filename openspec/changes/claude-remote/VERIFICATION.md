# Verification report — change `claude-remote`

## 1. Platform

macOS on Apple silicon (`aarch64-apple-darwin`), Python `/opt/homebrew/bin/python3`,
the live launch agent `com.jjohnson.realbook` on port 8900 with
`REALBOOK_HOME=/Users/jjohnson/Jazz`. Nothing was run on Windows or Linux.

## 2. What this change is

The voice coach and the remote-control surface: `POST /api/realtime/session`,
`POST /api/coach/turn`, the remote-command set used to drive the open page
(`/api/remote/...`), and the drills that let the app teach by itself.

## 3. What was proved

| Proof | Result |
|---|---|
| `test_app.py` (LaunchAgent environment) | **`ALL PASS`**, 0 FAIL, **57** coach tools |
| `remote: status answers` | pass |
| `remote: a command without the header is refused` | pass |
| `remote: a tool the coach doesn't have is refused` | pass |
| `remote: args must be an object` | pass |
| `remote: with no window open it says so` | pass — "RealBook Navigator isn't open in a window…" |
| `remote: the open page runs the command and the answer comes back` | pass |
| `remote: with two windows only the one used last acts` | pass (a+1 b+0) |
| `remote: focusing the other window moves control to it` | pass (a+0 b+1) |
| `remote: a stray answer is ignored` | pass |
| `remote: a window that never answers times out plainly` | pass |
| `the coach can run_drill` / `run_lesson` / `drill_status` / `stop_drill` / `last_take` | pass |
| `drills: an empty result is refused` / `drills: a result` | pass |
| `openspec validate claude-remote --strict` | valid |

Drill behaviour recorded during implementation (task 4.1): a correct take passed 2 of
2 tries ("E5 at bar 1, beat 1.0", "D#5 at bar 2, beat 1.3"); a take that stays on E
failed with "heard E5 there"; no page errors; `/api/drill/log` recorded both.

## 4. What was NOT verified

- **A drill with a real microphone (task 4.4) has not been run.** It needs a person
  and a working mic in front of the app; this environment has neither. The drill
  routes, the grading and the log are covered by `test_app.py`, but the live
  mic-to-grade loop is unproven here.
- Nothing was run on Windows or Linux.
- The change was not exercised through a packaged installer.

## 5. How to run the checks yourself

```sh
cd /Users/jjohnson/Jazz/RealBook-App
export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:REALBOOK_HOME" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
/opt/homebrew/bin/python3 test_app.py        # ALL PASS, 57 coach tools

cd /Users/jjohnson/Jazz && openspec validate claude-remote --strict
```

The three values are live secrets: export them into the process, never print them,
and never copy one into a file, a commit or a message.
