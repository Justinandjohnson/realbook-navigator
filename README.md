# RealBook Navigator

**[Open it in your browser](https://realbook.lyokoandco.com)** ·
**[Download the Mac app](https://github.com/Justinandjohnson/realbook-navigator/releases/latest)**

The web app is the whole thing — the library, the coach, and the ear that hears you play.
The Mac download is the same app as a signed, notarised window that runs on your own machine.

[![RealBook Navigator — 20 seconds](https://github.com/Justinandjohnson/realbook-navigator/releases/download/v0.16.10/brag.jpg)](https://github.com/Justinandjohnson/realbook-navigator/releases/download/v0.16.10/brag.mp4)

*Twenty seconds, no narration. Every frame is the real app. The horn you hear is a take
recorded inside it, and the notes drawn on screen are the ones it transcribed from that
same take — they stop exactly where the audio is cut.*

A local web app + AI coach for learning jazz standards and practising the saxophone. Pick an
instrument, find a tune, see its chart, and talk to a voice coach that can open scales,
fingerings, drills, changes and book pages on screen while it explains them — and that can
hear you play and tell you what to work on next.

## What it does

- **Find a tune** — search ~1,500 tunes per instrument across the Real Book / New Real Book
  volumes, each mapped to its exact page. Instruments: C, Bb, Eb, bass clef.
- **Chart viewer** — full page, zoomable (− / +, double-click, pinch, ctrl/⌘+scroll), with a
  reference panel beside it, and an editable chord grid over the printed page.
- **Changes, read from the page** — the chord changes and key of any chart, read off the page,
  labelled as machine-read (never presented as the authority).
- **The coach** — a real-time voice agent (OpenAI Realtime) with a fixed menu of 65 tools. It
  only ever names what to show; the app draws every diagram from its own data, so it cannot
  hallucinate a chart, a page or a fingering.
- **It hears you play** — the browser tracks pitch continuously and closes a phrase after you
  stop. A finished phrase reaches the coach as what you actually played, so it can comment
  while you practise instead of waiting for you to press a button.
- **It judges a take** — a recording is transcribed (Basic Pitch) and listened to by a Gemini
  audio model for time, tone, phrasing and how the line sits on the changes, with a named
  backup model when the first is saturated.
- **It knows the jazz vocabulary** — every judged take is also matched against the
  **Weimar Jazz Database** (456 hand-transcribed solos, ODbL) on interval sequences, so a
  phrase is called *common vocabulary* or *close to one solo* — naming a player, a tune and a
  bar only when the corpus actually names them.
- **Teach this tune** — a grounded lesson plan for a tune or bar range: the key, the harmonic
  concepts (ii-V-I, minor ii-V, dominants, modal), real drill pages from the shelf, and real
  book passages, climbing a 5-level curriculum.
- **Practice this key** — the key's sharps/flats and the fingering for every note of the scale,
  as a horizontal strip of big fingering diagrams.
- **Installs as an app** — a PWA, so it opens from the home screen on a phone or as a window on
  the desktop, and the shell still opens when the network is down (the API is never cached).

## Layout

    RealBook-App/        the app
      server.py            FastAPI: endpoints, the coach tool menu, per-visitor state
      static/index.html    the whole UI (one page, no build step)
      static/sw.js         the installable shell (version-stamped cache, never caches /api)
      audition.py          the take judge (Gemini audio, ordered model chain)
      wjd.py               the Weimar Jazz Database corpus + interval matching
      solo/transcribe.py   Basic Pitch -> notes
      listen/              chords, chroma, spectrum
      coach/               25 scales + a 5-level curriculum
      jam_essentials.json  curated jam-session tune list
      test_app.py          contract suite
      eval/                endpoint, cold-path and tool-call harnesses
    Library/             the reading machinery
      chordai.py           chart -> chords (hosted vision model)
      notation_ai.py       page -> notes, gated by a page check (refuses rather than invents)
      convert.py / notation.py   OMR (homr) -> MusicXML -> notes
      fingering.py + fingerings/sax.json   written note -> fingering schematic
      index_*.py           rebuild the search indexes

## Running it

Requires macOS with `/opt/homebrew/bin/python3` (3.14), `fastapi`, `uvicorn`, `pymupdf`,
`numpy`, `onnxruntime`, and `homr` for optical music recognition.

    cd RealBook-App
    python3 server.py

Then open <http://127.0.0.1:8900>. It binds loopback only; `REALBOOK_HOST` exposes it
deliberately, with `REALBOOK_TLS_CERT` / `REALBOOK_TLS_KEY` for HTTPS (an installable PWA
needs a secure context off loopback).

Keys are read from the environment, the macOS LaunchAgent, or a private `keys.json` kept
outside this repo. A visitor who saves their own key in Settings gets it stored against their
own browser, never as the instance key.

A new visitor gets **$5 of coach time** on the instance's keys — voice and the take judge —
and then adds their own key to continue. The meter is charged by the server, not reported by
the browser: a minute of talk is charged when the session is minted, a judged take when the
model answers, and the per-address grant limit stops a cleared cookie from refilling it.

## Honesty rules baked in

- Machine reads are always labelled, and say when a symbol came back unclear.
- The notation reader refuses a page it cannot read (rhythm-only staves, two-column layouts,
  text pages) instead of inventing notes.
- The judge may only name a player, tune or bar the corpus block actually names; with no match
  it says the phrase is not in the corpus.
- Every quote is stamped with its book and page.

## Tests

    cd RealBook-App
    zsh eval/run_all.sh

`test_app.py` (contract), `eval/eval_api.py` (every endpoint, with latency), `eval/eval_cold.py`
(first uncached hit of each cached path), `eval/eval_tools.js` (drives the coach tools in a real
browser, including deliberate refusals).

## Credits

Solo transcription uses [Basic Pitch](https://github.com/spotify/basic-pitch) (Spotify),
shipped under its own licence.

Phrase matching uses the **Weimar Jazz Database** (WJazzD) from the Jazzomat Research Project,
licensed **ODbL**. It is downloaded on first use and is not shipped with this repository.

## Not in this repository

The Real Book and exercise-book PDFs are copyrighted and are deliberately excluded, as are the
indexes and text derived from them. The app reads them from local folders (`RealBook-Eb/`,
`RealBook-All/`, `Exercises/`) that you supply yourself.
