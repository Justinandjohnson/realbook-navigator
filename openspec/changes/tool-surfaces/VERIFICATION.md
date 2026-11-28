# Verification report — change `tool-surfaces`

## 1. Platform

macOS on Apple silicon, Python `/opt/homebrew/bin/python3`, the live launch agent
`com.jjohnson.realbook` on port 8900 with `REALBOOK_HOME=/Users/jjohnson/Jazz`.
Nothing was run on Windows or Linux, and nothing through a packaged installer.

## 2. What this change is

The app's 58 coach actions used to be described in three places that could drift:
the schema in `server.py`, the handler in `static/index.html`, and the prose in
`COACH_INSTRUCTIONS`. Every surface was handed everything, whether or not it
could drive it. `RealBook-App/tools/catalog.py` is now the single description;
`voice`, `claude` and `codex` each read their own set from it; a tool whose
upstream is missing is left out rather than offered and then refused.

## 3. What was proved

| Proof | Result |
|---|---|
| The catalog is the old list, not a rewrite | `json.dumps(server.COACH_TOOLS, sort_keys=True) == json.dumps(catalog.TOOLS, sort_keys=True)` → `True`, 58 entries, first `read_screen`, last `judge_take` |
| The realtime payload fits the provider's gate | `instructions 9305 + tools 32635 = 41940 of 52000` (80.7 %) |
| No parameter carries a regex | walker over all 58 schemas → `[]` |
| One description per action | `58 entries, no duplicates` |
| Each surface gets each action once | `voice 58, claude 58, codex 58` |
| An unknown surface is refused plainly | `'nonsense' is not a surface this app has (it has voice, claude, codex)` |
| Page and catalog agree exactly | `58 handlers vs 58 entries; missing [] extra []` (set difference) |
| A real session still mints | live `POST /api/realtime/session` → **200** (`client_secret`, `expires_at`, `model`) |
| The whole suite | `test_app.py` → **`ALL PASS`**, 0 FAIL, **58** coach tools |
| Every change | 18 of 18 valid under `openspec validate --strict` |

The filter itself was measured rather than assumed: `catalog.as_tools("voice",
{"openai": False})` returns 57 entries (it drops `judge_take`), while the default
`available=None` returns all 58 — so the omission rule is live code, not a table
nobody reads.

## 4. What was NOT verified

- **No spoken round trip.** The Realtime credential was minted (200), but no live
  voice session was opened to confirm the provider accepts the filtered tool list
  in practice. The request-side equality is asserted; the provider does not echo
  tools back, so that half is unobserved.
- **No Claude or Codex client was driven.** The bridge surface was checked through
  `remote.py`'s own status/refusal paths (58 tools), not by pointing a real MCP
  client at it.
- **No tool was omitted on merit.** All 58 actions are drivable on all three
  surfaces today, so `voice`, `claude` and `codex` are identical sets. The
  omission mechanism exists and is tested through `available`, but no real action
  is excluded yet — that begins when an action needs a page capability the bridge
  cannot supply.
- **Not through the installer.** The installed `.app` is still v0.8.0; these
  changes are live in the browser app only (a `release.sh` run would cut the next
  version).
- **Behaviour of the actions themselves** is covered by the rest of `test_app.py`
  and the `eval/` probes, not re-proved here.

## 5. How to run the checks yourself

```sh
cd /Users/jjohnson/Jazz/RealBook-App
export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:REALBOOK_HOME" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
/opt/homebrew/bin/python3 test_app.py          # ALL PASS, 58 coach tools

cd /Users/jjohnson/Jazz && openspec validate tool-surfaces --strict
```

The three values are live secrets: export them into the process, never print them,
and never copy one into a file, a commit or a message.
