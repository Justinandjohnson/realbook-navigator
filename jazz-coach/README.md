# jazz-coach

Everything for Justin's jazz sax coaching and daily lessons, in one place.

| Folder | What's in it |
| --- | --- |
| `plugin/` | Source of the **jazz-coach** Claude plugin (v0.9.0) |
| `dist/jazz-coach.plugin` | The packaged plugin, ready to install |
| `teacher-docs/` | Links to the Drive teacher folder, and the first lesson's drill plan |

## What the plugin does

- **`jazz-coach` skill:** drop a gig clip and get a timestamped coaching report.
  - Gemini 4 Argon listens to the clip (through OpenRouter).
  - The sax line is separated out with Demucs, and the notes are transcribed.
  - The solo is compared against the Weimar Jazz Database for licks, and judged against the tune's real changes from your Real Book.
  - The report renders as an HTML page.
- **`jazz-teacher` skill:** daily 30-minute lessons, placement, a 4-week plan and Sunday check-ins. The app runs the lessons as self-graded drills.
- **`realbook` MCP bridge:** Claude talks to RealBook Navigator at `http://127.0.0.1:8900`, using only the Python standard library.

## Install

1. In the Claude desktop app, open `dist/jazz-coach.plugin` and press Install. Or use the card in chat.
2. Keep RealBook Navigator running (LaunchAgent `com.jjohnson.realbook`).
3. Live control and drills need the app's remote-control and drills feature, which lives on the branch `feat/claude-remote`. Merge it into master and restart the app.
4. Coaching runs need an OpenRouter key: `OPENROUTER_API_KEY`, or the file `~/.config/jazz-coach/openrouter_key`. Never commit a key.

## Rebuild the package

```bash
cd jazz-coach/plugin && zip -qr ../dist/jazz-coach.plugin . -x "*.DS_Store" -x "*__pycache__*"
```
