# Design

## The corpus is fetched, never committed

`wjd.py` holds `WJD_URL = "https://jazzomat.hfm-weimar.de/download/downloads/wjazzd.db"`
and downloads into the app's data root (`BASE / "wjd" / "wjazzd.db"`), never into the
repo: it is 20+ MB of third-party data under the ODbL, and the repo is public.
The download writes `.part`, checks the file is over 1 MB **and** that
`select count(*) from solo_info` answers, then renames. A failed download leaves the
previous copy untouched and the app says the corpus is unavailable — it never
pretends a match happened.

## Matching is on the notes the app determined

`match(notes)` takes the take's transcribed notes (`midi`, `start` seconds), converts
to a pitch sequence, and walks every window of 5 to 10 notes (4 to 9 intervals). For
each window the interval tuple is looked up in a prebuilt index
`index[intervals] -> [(melid, note_index)]`, pickled beside the database and rebuilt
when the database's mtime changes. Transposition independence is the point: the same
shape in another key is the same phrase.

Each hit is completed from the database — `solo_info` for performer, title,
instrument, style, key; `melody` for the bar and beat of its first note; `beats` for
the chord sounding there — and the count across the corpus decides the word:
`no match in corpus`, `rare - close to a specific solo` (two or fewer), otherwise
`common - shared jazz vocabulary`.

## The evidence joins the evidence the judge already has

`judge()` keeps hearing the audio. It gains `corpus=`, a short text block:

    PHRASES FROM THE JAZZ CORPUS (interval match, transposition-independent):
    - 8 notes, rare (2 in 456 solos): John Coltrane, "Giant Steps", bar 9 beat 3, B maj7
    - 5 notes, common (37 in 456 solos): shared bebop vocabulary

The prompt states the block is evidence from the corpus, not a quotation, and that the
verdict may not name a player, tune or bar the block does not name. When the corpus is
missing, the block says so and the judge proceeds on the audio alone — a silent
degradation would make a normal take look like a suspiciously unmatched one.

## Where it surfaces

`/api/solo/result` carries `corpus: {available, phrases: [...], index_built_at}`, the
take card prints one sentence ("a phrase you played is close to Coltrane's line in
Giant Steps, bar 9"), and the coach gets `match_licks {id}` so it can answer "who does
that sound like" without guessing.

## Licensing

The database is ODbL: attribution to the Jazzomat Research Project and a statement
that matches are derived data appear in `README.md` and in the app's settings note.
