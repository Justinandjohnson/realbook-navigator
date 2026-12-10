# The judge listens, then checks what it heard against the jazz solo corpus

## Why

A take is judged today by one voice: `audition.py` sends the recording to OpenAI
`gpt-audio` and asks a jazz saxophone teacher what it heard. That ear is real, but it
has no memory of the jazz tradition — it cannot say that a phrase is the common
language of the idiom, or that it is close to one specific player's line.

The **Weimar Jazz Database (WJazzD)** is exactly that memory: 456 hand-transcribed
solos with performer, title, instrument, style and key, every note carrying its bar,
beat and the chord under it, published under the ODbL by the Jazzomat Research
Project. The Claude plugin already knows how to match it (`lick_match.py`: interval
n-grams of 4 to 9 intervals, transposition-independent, with rarity = common
vocabulary versus close to a specific solo), but nothing in the app does.

## What changes

- The corpus is downloaded once, verified, and kept with the app's own data, so the
  app can match without the plugin.
- The transcription the app already makes (Basic Pitch) is what gets matched — the
  notes the app determines, not the model's impression of them.
- The matcher's evidence joins the judge: the compact list of matched phrases
  (who, tune, where, chord, rarity) is part of the prompt, and the verdict may use
  it and must not invent beyond it.
- The take record carries the matches, the take card shows a plain sentence, and the
  coach gets a tool to ask for them.

## Out of scope

- Changing the audio model, or grading a take without hearing it.
- Shipping the corpus inside the repo (it is a third-party database; it is fetched,
  not committed).
- Any claim that matching proves intent: a shared interval shape is evidence of
  vocabulary, not of a quotation.

## Impact

`wjd.py` (new), `audition.py` (prompt + call), `server.py` (route wiring, take
record, download state), `static/index.html` (one line on the take card),
`tools/catalog.py` (one tool), `test_app.py` (guards), `README.md` (ODbL).
