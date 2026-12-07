# RealBook Navigator

**[Open it in your browser](https://realbook.lyokoandco.com)** ·
**[Download the Mac app](https://github.com/Justinandjohnson/realbook-navigator/releases/latest)**

The web app is the whole thing — the library, the coach, and the ear that hears you play.
The Mac download is the same app as a signed, notarised window that runs on your own machine.

A local web app + AI coach for learning jazz standards and practising the saxophone.

Pick an instrument, find a tune, see its chart, get a backing-track link, and talk to a
voice coach that can open scales, fingerings, drills, changes and book pages on screen
while it explains them.

## What it does

- **Find a tune** — search ~1,500 tunes per instrument across the Real Book / New Real Book
  volumes, each mapped to its exact page. Instruments: C, Bb, Eb, bass clef.
- **Chart viewer** — full page, zoomable (− / +, double-click, pinch, ctrl/⌘+scroll), with a
  reference panel beside it.
- **Changes, read from the page** — the chord changes and key of any chart, read off the page
  by a vision model and labelled as machine-read (never presented as the authority).
- **Practice this key** — the key's sharps/flats and the fingering for every note of the scale,
  as a horizontal strip of big fingering diagrams.
- **Teach this tune** — a grounded lesson plan for a tune or a bar range: the key, the harmonic
  concepts (ii-V-I, minor ii-V, dominants, modal), real drill pages from the shelf, and real
  book passages.
- **The coach** — a voice agent with a fixed menu of 25 tools. It only ever names what to show;
  the app draws every diagram from its own data, so it cannot hallucinate a chart.

## Layout

    RealBook-App/        the app
      server.py            FastAPI: endpoints + the coach tool menu
      static/index.html    the whole UI (one page, no build step)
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
and `homr` for optical music recognition. Optical reading uses an OpenAI key; the coach's
turn gate uses an OpenRouter key.

    cd RealBook-App
    python3 server.py

Then open <http://127.0.0.1:8900>. Keys are read from the environment, or from a private
`keys.json` (`{"OPENAI_API_KEY": "...", "OPENROUTER_API_KEY": "..."}`) kept outside this repo.

## Honesty rules baked in

- Machine reads are always labelled, and say when a symbol came back unclear.
- The notation reader refuses a page it cannot read (rhythm-only staves, two-column layouts,
  text pages) instead of inventing notes.
- Every quote is stamped with its book and page.

## Tests

    cd RealBook-App
    zsh eval/run_all.sh

`test_app.py` (contract), `eval/eval_api.py` (every endpoint, with latency), `eval/eval_cold.py`
(first uncached hit of each cached path), `eval/eval_tools.js` (drives all 25 coach tools in a
real browser, including deliberate refusals).

## Not in this repository

The Real Book and exercise-book PDFs are copyrighted and are deliberately excluded, as are the
indexes and text derived from them. The app reads them from local folders (`RealBook-Eb/`,
`RealBook-All/`, `Exercises/`) that you supply yourself.
