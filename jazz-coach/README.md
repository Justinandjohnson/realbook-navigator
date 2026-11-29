# RealBook Jazz Coach

> Releases are published from **Justinandjohnson/jjohnson-plugins**
> (`plugins/jazz-coach/`). This folder is the working copy.

## Auto-sync

A post-commit hook publishes any change under `jazz-coach/plugin/`:

1. copies the releasable subset (never `skills/jazz-teacher` or `teacher-docs`)
   into `~/Documents/plugin-releases/jjohnson-plugins`
2. bumps the patch version, rebuilds `dist/jazz-coach.plugin`
3. commits, tags `jazz-coach--vX.Y.Z`, pushes
4. refreshes the local Claude and Codex installs

Install the hook once with `jazz-coach/install-hooks.sh`; publish by hand with
`jazz-coach/sync-to-marketplace.sh`. Log: `${TMPDIR:-/tmp}/jjplugins-sync.log`.

A jazz teacher for Claude and Codex that works through the **RealBook Navigator**
app on your own machine. It finds a tune in the edition your instrument reads,
reads the changes, plans a lesson from where you left off, runs drills that record
and grade every try, asks the app's ear to judge the recording, splits a take into
its parts, names the chords bar by bar, and saves your checkpoint so the next
session resumes.

The plugin is a thin client. All the music lives in the app: the books, the chord
reads, the ear, the transcriber and the instrument profile.

## What you need

- **RealBook Navigator** installed and running — the app serves its API at
  `http://127.0.0.1:8900`.
- `python3` on `PATH` (the MCP server is standard library only).
- An account for whichever client you use (Claude Code, the Claude desktop app, or
  Codex).

## Install — Claude Code

```sh
claude plugin marketplace add Justinandjohnson/realbook-jazz-coach
claude plugin install jazz-coach@realbook
```

## Install — Claude desktop app

Open `dist/jazz-coach.plugin` and press **Install**.

## Install — Codex

```sh
codex plugin marketplace add Justinandjohnson/realbook-jazz-coach
codex plugin add jazz-coach@realbook
```

Codex does not expand `${CLAUDE_PLUGIN_ROOT}` inside a plugin's `.mcp.json`, so
register the server in `~/.codex/config.toml` as well (the same block ships in
`plugin/codex/config.toml`):

```toml
[mcp_servers.realbook]
command = "/opt/homebrew/bin/python3"          # any python3 with the stdlib is fine
args = ["<path to this repo>/plugin/mcp/realbook_mcp.py"]
startup_timeout_sec = 30
tool_timeout_sec = 300

[mcp_servers.realbook.env]
REALBOOK_URL = "http://127.0.0.1:8900"
```

## What it can do

The coach reads the app's own tool catalog — **61 actions** — and drives them on
the open window: search a book, open a tune, show the changes, start a lesson,
record, transcribe, judge the take, separate stems, name the chords, tune, metronome,
band playback, MIDI export by part, and `save_lesson_checkpoint` so progress
survives between sessions.

Over MCP it exposes **17 tools**, including `realbook_status` (which returns the
learner profile: the horn you play, the eleven instruments, and your checkpoint),
`realbook_find_tune`, `realbook_changes`, `realbook_lesson_plan`, `realbook_do`
and `realbook_do_steps`.

## Layout

```
.claude-plugin/marketplace.json     Claude Code marketplace
.agents/plugins/marketplace.json    Codex marketplace
plugin/                             the plugin itself
  .claude-plugin/plugin.json
  .codex-plugin/plugin.json
  .mcp.json
  mcp/realbook_mcp.py               the MCP server (17 tools)
  skills/jazz-coach/SKILL.md        clip analysis and frank coaching
  codex/config.toml                 the Codex MCP registration snippet
dist/jazz-coach.plugin              packaged plugin for the Claude desktop app
```

## Limits worth knowing

- Nothing is headless: every action drives an **open** app window.
- The ear is an opinion, not a measurement. The app prints the confidence it
  returns.
- The chord read comes from the E-flat edition and carries no bar boundaries, so
  an exact printed-bar claim is not supported.
