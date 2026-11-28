# Visual specs for the jazz teacher

Rules for every visual:
- **Written alto names everywhere** (E♭ edition): labels, staff, buttons, captions. Never show concert names.
- **Sound:** play at concert pitch = written − 9 semitones (written C5 sounds E♭4). Use Web Audio (a soft sine or triangle with a short attack and release), ▶ buttons only, no autoplay.
- **Colours:** personality notes (the 3 and 7 of a chord) are warm (amber/coral); other chord tones (1, 5, tensions) are cool (teal/blue); everything else is neutral gray. Correct = success green, wrong = danger red. Use the host's CSS variables or colour classes so dark mode works.
- **Text:** a title of 5 words or fewer, labels of 1–3 words. Explanation goes in chat (at most 4 lines), not in the visual.
- **Fallback:** if there's no inline visual tool, build the same thing as a single-file HTML artifact.

## 1. Chord explorer (piano + staff)

- **Screen:** a 2-octave piano keyboard, written C4–C6 (15 white keys, black keys drawn on top). Below it, a treble staff with the chord stacked as whole notes (a chord) and, next to it, the same notes as an arpeggio.
- **Lit keys:** each chord tone is filled and carries its degree number (1, 3, 5, 7, 9, sus4…). The 3 and 7 (or the 4 in a sus chord) are warm; the 1 and 5 are cool.
- **Labels:** the note name on each lit key (written pitch, e.g. "D♯"), the chord symbol as the title, and a one-word feel tag ("bright", "floaty", "bluesy", "dark").
- **Controls:** chord buttons along the top (e.g. B7sus4 · BMaj7 · F♯−7 · B7) that relight both keyboard and staff; ▶ Chord (all notes together); ▶ Arpeggio (1-3-5-7 up, 300 ms each). When switching chords, briefly outline the notes that changed (e.g. E → D♯).
- **Sound:** concert = written − 9.

## 2. Personality-note staircase

- **Screen:** a row of chord blocks for the section (e.g. the "Yes or No" bridge: F♯−7♭5, B7♭9, E−7, A7, D−7, G7, CMaj7, F♯−7, B7), each block's width proportional to its bars. Above the blocks, one note per chord on a treble staff (written pitch), connected by a line so the descending staircase is visible (E, D♯, D, C♯, C, B, B, A, A).
- **Labels:** chord symbols under the blocks, the note name and its role ("3" or "7") above each note.
- **Colours:** all staircase notes warm; chord blocks neutral; the playing block highlighted.
- **Animation:** ▶ plays the staircase one note per chord at a chosen tempo (slider 40–120 bpm, 2 beats per bar), lighting each block and note as it sounds. Respect reduced-motion (highlight without movement).
- **Sound:** concert = written − 9; optional soft root in the bass an octave below.

## 3. Form map

- **Screen:** horizontal blocks for each section (A, A, B, A), widths proportional to bar counts, bar counts printed inside ("A · 14"). The total ("58 bars") on the right. Optional thin tick marks per bar.
- **Colours:** A sections one cool colour, B (bridge) warm, the current section outlined.
- **Labels:** the section letter and bar count; the first chord of each section under it (written pitch).
- **Interaction:** clicking a block shows its chord list underneath; ▶ steps through the form at tempo, moving a marker bar by bar (count out loud with it).
- **Example ("Yes or No"):** A 14 · A 14 · B 16 · A 14 = 58.

## 4. Drill result card

- **Screen:** a treble staff for the drilled bars (written pitch). Target notes drawn as outlined noteheads at their bar and beat; the notes he played drawn as filled noteheads at the time they were heard.
- **Checks:** under each target, ✓ (success green) or ✗ (danger red), with "heard X" for a miss ("heard E5 on bar 2, beat 1").
- **Header:** the drill title, the try number and streak ("Try 3 · 2 in a row"), pass or fail.
- **Footer:** ONE line in chat, not in the card: a specific praise or one fix.
- **Data:** from `drill_status` (last_try checks) or `last_take` (bar, beat, note).
- **Sound:** ▶ Target (the example) and ▶ You (his notes, if available), concert = written − 9.
