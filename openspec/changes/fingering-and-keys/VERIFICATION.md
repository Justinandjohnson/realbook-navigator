# Verification report - change `fingering-and-keys`

## 1. Platform

macOS on Apple silicon, Python `/opt/homebrew/bin/python3`, the live launch agent
`com.jjohnson.realbook` on port 8900 with `REALBOOK_HOME=/Users/jjohnson/Jazz`.
Nothing was exercised on Windows, Linux, or through the packaged installer.

## 2. What this change is

Two near-misses found by a full sweep of the running app: a bare note name was
refused with a range the chart did not have, and an editor seeded a C# minor tune
but showed the key as C.

## 3. What was proved

| Proof | Result |
|---|---|
| `GET /api/fingering/Bb` | 404 naming `Bb3, Bb4, Bb5` - the octaves, not a guess |
| `GET /api/fingering/Eb` | 404 naming `Eb4, Eb5, Eb6` |
| `GET /api/fingering/{Bb3,Bb4,Bb5,C4,F6}` | 200 `image/svg+xml`; the three B flats have **three distinct** drawings |
| `GET /api/fingering/F#6`, `/Zz` | 404 in one plain sentence, no traceback |
| Page `show_fingering` bare note | `ok:false` with the octave sentence |
| Page `show_fingering` `Bb4` | `ok:true`, shown |
| Editor key list | 17 options, includes `C#` |
| Editor seed, AUTUMN LEAVES (rb1/41, Eb) | key `C#`, minor ticked, 32 bars, 25 chords |
| `test_app.py` | `ALL PASS`, 0 FAIL, 58 coach tools (389 checks) |
| `eval/*` (20 probes) | all green, incl. `INTEROP OK 300/300` and every adversarial probe |
| Browser 1280x800 + 402x874 | panes exclusive, editor seeds, map 7/21, `errs: []` |

## 4. What was NOT verified

- **No person played into the microphone** during this sweep: the drill and the ear
  were exercised earlier with a granted fake microphone, not with a real horn.
- **No real DAW/Logic import** and no spoken Realtime round trip; the MIDI and the
  session are checked byte-level and by request/response only.
- **Not through the installer** at the time of this report - the shipped `.app` was
  still v0.8.0; a `release.sh` run is what carries this to `/Applications`.
- The fingering schematics were checked to be *distinct per octave*, not checked
  against a printed fingering chart by a saxophonist.
- Only the two tunes probed in this sweep (AUTUMN LEAVES in Eb, plus the search hit
  variety) were opened in the editor.

## 5. How to run it yourself

```sh
curl -s http://127.0.0.1:8900/api/fingering/Bb          # names the octaves
curl -s -o /tmp/bb4.svg http://127.0.0.1:8900/api/fingering/Bb4   # a real drawing

cd /Users/jjohnson/Jazz/RealBook-App
export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:REALBOOK_HOME" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
/opt/homebrew/bin/python3 test_app.py                   # ALL PASS, 58 coach tools
```

The three values are live secrets: export them into the process, never print them,
and never copy one into a file, a commit or a message.
