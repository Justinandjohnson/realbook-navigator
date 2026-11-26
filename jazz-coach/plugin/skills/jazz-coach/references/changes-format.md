# The changes file (`--changes-file`)

Gives the coach a tune's real chord changes, so it never has to remember them. Three forms work.

## 1. Bar-by-bar layout (best: unlocks the bar-alignment test)

```json
{
  "source": "Real Book Vol. 1 (Eb), p. 405 - layout read from the chart image",
  "title": "Yes or No",
  "composer": "Wayne Shorter",
  "instrument": "Eb",
  "form_note": "A = 14 bars incl. 1st/2nd ending, bridge 16, AABA = 58; D.S. al 2nd ending",
  "layout": {
    "form": ["A", "A", "B", "A"],
    "sections": {
      "A": [["B7sus4", 4], ["BMA7", 4], ["F#-7", 0.5], ["B7", 0.5], ["EMA7", 0.5], ["D7", 0.5], ["GMA7", 2], ["C#-7", 2]],
      "B": [["F#-7b5", 2], ["B7b9", 2], ["E-7", 2], ["A7", 2], ["D-7", 2], ["G7", 2], ["CMA7", 2], ["F#-7", 1], ["B7", 1]]
    }
  }
}
```

- `instrument` is the edition the chord symbols are written for: `Eb` (alto, bari), `Bb` (tenor, soprano), `C` (concert), `BassClef`.
- Each section is a list of `[chord, bars]`. Two chords in one bar are `0.5` each.
- `form` is the order one chorus plays the sections in, after repeats, endings and D.S./D.C. are unrolled. Sections can be named anything (`A1`, `A2`, `B`, `C`), so a 1st ending and a 2nd ending become two different sections when they differ.
- The bars must add up to one full chorus. The coach uses that total as the form length, so `--form-bars` is not needed.
- Chord spellings understood: `MA7 / MAJ7 / maj7 / Δ / M7`, `- / m / mi / min`, `-MA7 / mMaj7`, `-7b5 / m7b5 / ø`, `o7 / dim7`, `7, 9, 13, alt, 7b9, 7#11...`, `sus / 7sus4`, `6`, slash chords (the bass note is ignored).

### Reading a chart into a layout

1. Look at the page image (`realbook_chart_image`). Count bars line by line. A `%` bar repeats the previous chord.
2. Use the machine-read list (`realbook_changes`) only to double-check spellings: it lists the chords in order, not bars, and can misread a symbol.
3. Unroll repeats, 1st/2nd endings, segno/coda and D.S. into one straight chorus.
4. Check that the bar total matches a published bar count when one is easy to find. If they disagree, say so to the user.

## 2. Bridge output as-is

Save the JSON that `realbook_changes` returns. It has the chord list but no bars, so the coach uses the chords as fact and does not test bar alignment.

## 3. Plain text

Any text, such as chords typed from a lead sheet. It is passed to the coach as written. Say in the text which pitch it is (concert or the player's horn).

## What the alignment test does

With a layout, the coach slides the chord grid across the solo to find where the bars most likely fall. It then runs the same search at misaligned positions all over the chorus to see what chance looks like. The result controls what the report may say:

| Result | Meaning | What the report may claim |
| --- | --- | --- |
| supported | The real fit beats chance by a clear margin | Which chord a moment falls on, as "likely" |
| leaning | Beats chance, but by a small margin | Chord under a timestamp only as "possible" |
| not provable | No better than chance (lines sit in one key centre) | Never the chord under a timestamp |

Validation: a synthetic solo made of chord tones (and one with 50% random in-key notes) comes out supported at the right downbeat. Random notes in the right key come out not provable in 9 of 10 trials (1 false "leaning"). The Yes or No gig comes out leaning.
