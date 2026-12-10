# Verification — solo-corpus (0.16.0)

## Measured on this machine

The corpus is real and answers with players, tunes, bars and chords:

- `wjd/wjazzd.db` 42 512 384 bytes, `select count(*) from solo_info` = **456**.
- Index built: **817 447** interval keys, pickle `wjd_index_5_10_v2.pkl`.
- A window fed back from melid 1 (Art Pepper, Anthropology) returned 2 phrases, both
  `rare - close to a specific solo`, bars 0 and 1, chord Bb6/C-7.
- A repeated-pitch take returns **0 phrases** — flat windows are skipped, so a scale
  of one note can never be told it echoes a famous solo.
- Buckets shared by more than 60 solos print `at least N occurrences`, not a false count.

The judge is Gemini and hears the whole take:

- `gemini-4-hydrogen` via `generateContent` (one model, no fallback list).
- 144-note take `f1cd76c5925e470a`: 200 in 34.2 s, `heard.notes 144`, `measured 144`,
  verdict naming 36 bars of one repeated pitch, corpus 0 phrases.
- 9-note take `fb47750396334582`: 200 in 19.9 s, 5 phrases, top
  `9 notes, rare - close to a specific solo, bar 46 — Steve Turre, If I Were a Bell`.
- `notes[:48]` truncation removed (was 33% of a 144-note take); `chords` cap 128;
  `focus` (the drill's missed bars) now travels from the page to the ear.
- `/api/solo/result` returns `audition`, `audition_at`, `corpus`.
- Suite **ALL PASS**; realtime budget 51 968 of 52 000.

## Not measured

- A second recording of a real saxophone — the takes used are the ones already on disk.
- A sustained model outage longer than the three attempts (2 s, 5 s) allow.
- Whether Gemini's transcription of a dense bop line exceeds the 400-note prompt cap;
  the cap exists and would be named in the prompt if hit.
- The Claude/Codex MCP surface quoting the corpus end to end (the tool returns it; no
  agent session was driven against it in this release).
