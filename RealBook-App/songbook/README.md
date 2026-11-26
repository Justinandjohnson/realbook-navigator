# `songbook` — the `irealb://` wire shape

This file pins the format from primary sources, not memory. The `irealb://`
format is public knowledge with permissively-licensed reference parsers
(`ironss/accompaniser` Lua MIT, `pianosnake/ireal-reader` JS MIT,
`drs251/pyRealParser` Python MIT, `koedame/chordsketch` Rust MIT,
`seajaysec/ireal-mcp` TS MIT), and the decoder here is checked against them.
No iReal Pro content — no chart file, playlist, SoundFont, style data or
branding — is embedded, shipped or required.

## 1. The envelope

```
irealb://<percent-encoded payload>
```

The payload is **standard `%XX` percent-encoding** (RFC 3986; space is `%20`,
never `+`). There is no base64 and no deflate anywhere: the only encoding is
percent-encoding around a small obfuscated chord string.

* **Single song** — the payload is one song.
* **Playlist** — songs are joined by **`===`**, and the **final** `===`-segment is
  the **playlist name**, not a song.

## 2. The fixed field list (export format)

A song is fields separated by `=`. The raw layout is ten fields:

| # | Field | Notes |
|---|---|---|
| 1 | Title | |
| 2 | Composer | `LastName FirstName` |
| 3 | *(unused legacy slot)* | empty |
| 4 | Style | e.g. `Medium Swing` |
| 5 | Key | `C`, `Eb`, `F#-` (a trailing `-` means minor) |
| 6 | Transpose (semitones) | usually empty |
| 7 | **Music** | starts with the sentinel `1r34LbKcu7` |
| 8 | CompStyle | optional |
| 9 | BPM | e.g. `0` |
| 10 | Repeats | e.g. `0` |

Because empty fields collapse when the string is split on `=+`, the parsers key
**the layout off the non-empty part count** and locate the music field by its
sentinel. This codec does the same (`parse_song`):

| Non-empty parts | Layout |
|---|---|
| 7 | `Title=Composer=Style=Key=Music=BPM=Repeats` |
| 8, `parts[4]` is the sentinel | `Title=Composer=Style=Key=Music=Comp=BPM=Repeats` |
| 8, `parts[5]` is the sentinel | `Title=Composer=Style=Key=Transpose=Music=BPM=Repeats` |
| 9 | `Title=Composer=Style=Key=Transpose=Music=Comp=BPM=Repeats` |

## 3. The sentinel

The literal seven characters **`1r34LbKcu7`** prefix the (scrambled) music
field. It is not file magic and not HTML — it is how every parser finds the
music field.

## 4. The three substitutions

Applied to the **plain** chart string. Encode compresses; decode expands.

| Plain | Encoded token |
|---|---|
| three spaces `"   "` | `XyQ` |
| space + bar line `" \|"` | `LZ` |
| bar line + space + repeat-measure `"\| x"` | `Kcl` |

`LZ|` therefore appears when the input had `" ||"` (the replacement is
left-to-right). **Order:** on encode, `"   "→XyQ` first, then `" |"→LZ`, then
`"| x"→Kcl`. On decode the reverse: `XyQ→"   "`, `LZ→" |"`, `Kcl→"| x"`.

## 5. The shuffle (`obfusc50`)

`irealcodec.obfusc` — **self-inverse** (encode and decode call the same
function). Walk the string in 50-character blocks (counted in characters, not
bytes):

* indices `0..4` ↔ `45..49` (5 swaps)
* indices `10..23` ↔ `26..39` (14 swaps)
* indices `5..9`, `24..25`, `40..44` are left untouched
* a block with **fewer than 2 characters after it** is appended unscrambled
* the final tail (≤50 chars) is appended unchanged

Ported exactly from `pianosnake/ireal-reader/unscramble.js` and
`pyRealParser._unscramble_chord_string`.

## 6. The plain chart grammar

Per the official Custom Chord Chart Protocol, used by `parse_plain`:

* **Bar lines** `|` single, `[` open double, `]` close double, `{` open repeat,
  `}` close repeat, `Z` final thick.
* **Time** `T44 T34 T24 T54 T64 T74 T22 T32 T58 T68 T78 T98 T12` (`T12` is 12/8).
* **Sections** `*A`..`*D`, `*V` verse, `*i` intro; `S` segno, `Q` coda, `f`
  fermata. A section marker may be written `,*B,` (a comma separator on each
  side), and a bar may carry two (`*A*A`).
* **Endings** `N0 N1 N2 N3`.
* **Staff text** `<...>` (e.g. `<Fine>`, `<D.C. al Coda>`, `<8x>`).
* **Vertical space** `Y`, `YY`, `YYY`.
* **Chords** root (`C C# Db D D# Eb E F F# Gb G G# Ab A A# Bb B`, and `W` the
  invisible root) + quality + optional `/bass`. `n` is N.C.
* **Repeat/slash** `x` repeat one measure, `r` repeat the previous two,
  `p` a slash (repeat the preceding chord).
* **Chord size** `s` narrower, `l` normal.
* An **alternate chord** is a parenthesised chord that starts with a note letter
  (`C^7(Db^7/F)`); a parenthesised quality (`7(b5)`, `7(#9)`) starts with a
  flat/sharp/digit and stays part of the chord.
* A **comma** packs several chords at one beat; a **space** is a new beat.

## 7. The model

`model.py` holds the frozen chart shape: `{id, title, composer, style, key,
minor, tempo, time, sections[], bars[]}`; a bar is `{section, cells[], repeat,
ending, final, rehearsal}`; a cell is `{beat, chord, alternate}` (plus
`unclear: true` when the codec met a token it could not recognise as a chord).

## 8. Fidelity

`decode(encode(c)) == c` field for field, for **every one of the 2,237 charts**
in the vendor's own published playlists used as test data. The fixture set is
**test data only** and is never shipped; it lives outside the repository.
