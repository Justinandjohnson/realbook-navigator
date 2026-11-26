# Proposal — `claude-remote`

## Why

The voice coach can already do everything a teacher at your shoulder would do: open a
tune, loop bars, slow the recording, run the metronome, tuner and band, pin notes to the
chart and log practice. All of it goes through one fixed menu of actions, `COACH_TOOLS`,
run in the page by `window.Coach.act`. But only the voice coach can call that menu.

Claude, working through the RealBook bridge (the `realbook` MCP server in the
jazz-coach plugin), can read the app's data but cannot touch the screen. A daily lesson
can't set itself up, and the practice log in the page's IndexedDB is out of reach.

This change gives Claude the **same** menu, and nothing more. It adds no new actions and
no new powers. It adds a second way to reach the actions the voice coach already has.

## What changes

- **`remote.py`** (new, about 170 lines). A command queue with a Server-Sent Events
  stream to the open page:
  - `POST /api/remote/command {tool, args, timeout}` sends one command and returns the
    page's answer.
  - `GET /api/remote/stream?client=` is the page's channel.
  - `POST /api/remote/result` carries the page's answer back.
  - `POST /api/remote/focus` records which window the player used last.
  - `GET /api/remote/status` reports open pages and the current controller.
- **`server.py`:** two lines include the router, with the tool names taken from
  `COACH_TOOLS`.
- **`static/index.html`:** a 37-line listener. It runs each command through
  `Coach.act` and shows a short "Claude: …" notice for every action except
  `read_screen`, so the player always sees what was done.

## Safety

- **Only the coach's own tool names are accepted.** Anything else is refused with 400.
- **One window acts:** the visible window the player focused last. Two open windows
  never both act.
- **Writes need the `X-RealBook-Remote: 1` header.** A cross-site page can't send it
  without a CORS preflight, which this server never grants. That closes the
  drive-by-website path to the local port.
- **No window open: 409.** A window that doesn't answer: 504 after the timeout (1–60 s).
  Nothing waits forever.

## Not in scope

- Microphone and audio permissions stay the browser's. The tuner reports when the
  microphone is waiting for permission, just as it does for the voice coach.
- Bar-numbered loops and notes still need a bar map, made by the player or computed by
  the band. Claude is told so by the tools' own answers.
