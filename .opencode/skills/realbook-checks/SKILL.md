---
name: realbook-checks
description: Run the RealBook Navigator checks that gate a merge or a release — the in-process test suite (it must print ALL PASS) and every OpenSpec change validating strictly. Use when asked to test, check, verify or gate the app, or to confirm a change is ready to merge or release.
license: MIT
metadata:
  author: realbook
  version: "1.0"
---

# RealBook Navigator — the checks

The run before a merge is the same one a release uses, and it runs on this
machine. There is no hosted pipeline. Two gates, both already scripted.

## 1. The test suite

`RealBook-App/test_app.py` is an in-process `TestClient` test (`import server`),
so it must be run with the environment the launch agent already holds.

```sh
cd /Users/jjohnson/Jazz/RealBook-App
export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c 'Print :EnvironmentVariables:REALBOOK_HOME' ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c 'Print :EnvironmentVariables:OPENAI_API_KEY' ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c 'Print :EnvironmentVariables:OPENROUTER_API_KEY' ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
/opt/homebrew/bin/python3 test_app.py
```

- Use `/opt/homebrew/bin/python3`. `/usr/local/bin/python3` is broken on this
  machine.
- **Good result:** the final line is exactly `ALL PASS`.
- **Bad result:** any line beginning `FAIL`; report those lines verbatim, and
  never report the gate as passed when the suite did not print `ALL PASS`.
- The three values are live secrets. Export them into the process — never print
  them, never copy one into a file, a commit or a message. If the plist is
  missing, or does not carry one of the three, say so plainly and stop: do not
  run the suite against an empty environment and call the result a pass.
- The suite asserts the coach tool count, so a tool added without that
  assertion updated fails here.

## 2. Every change validates

```sh
cd /Users/jjohnson/Jazz
for d in openspec/changes/*/; do
  n=$(basename "$d"); [ "$n" = archive ] && continue
  openspec validate "$n" --strict || echo "FAILED $n"
done
```

- **Good result:** `Change '<name>' is valid` for every change.
- **Bad result:** `FAILED <name>` — name the change and show what the validator
  said. `openspec list` shows the changes and their task progress.

## Do not invent a third way

Both gates are the first two stages of
`RealBook-App/src-tauri/scripts/release.sh`. When the verdict is all you need,
run that script — or the `realbook-release` skill — instead of re-deriving the
commands here.
