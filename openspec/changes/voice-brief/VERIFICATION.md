# Verification report — change `voice-brief`

## 1. Platform

macOS on Apple silicon (`aarch64-apple-darwin`), Python `/opt/homebrew/bin/python3`,
the live launch agent `com.jjohnson.realbook` on port 8900 with
`REALBOOK_HOME=/Users/jjohnson/Jazz`. Nothing was run on Windows or Linux.

## 2. What this change is

The voice coach's brief: the system prompt, the tool list it is given, and the
spoken/printed coaching the app produces from a chart, a take or a drill.

## 3. What was proved

| Proof | Result |
|---|---|
| `test_app.py` (LaunchAgent environment) | **`ALL PASS`**, 0 FAIL, **57** coach tools |
| `the coach can …` action checks | pass for every action in the brief |
| `the tool list and the page's actions agree in count` | pass — 57 tools |
| `POST /api/coach/turn` | answered during the suite |
| `openspec validate voice-brief --strict` | valid |

The brief's tool list and the page's own action table agree 1:1 at 57 tools, which is
the check that keeps a tool the coach can name from drifting out of the page and a
page action from drifting out of the coach.

## 4. What was NOT verified

- **No live Voice Mode session was driven** (a real spoken conversation over the
  Realtime API). The turn route and the tool list are covered in-process by
  `test_app.py`, but a real microphone-speaker round trip is unproven here.
- Nothing was run on Windows or Linux.
- The change was not exercised through a packaged installer.

## 5. How to run the checks yourself

```sh
cd /Users/jjohnson/Jazz/RealBook-App
export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:REALBOOK_HOME" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
/opt/homebrew/bin/python3 test_app.py        # ALL PASS, 57 coach tools

cd /Users/jjohnson/Jazz && openspec validate voice-brief --strict
```

The three values are live secrets: export them into the process, never print them,
and never copy one into a file, a commit or a message.
