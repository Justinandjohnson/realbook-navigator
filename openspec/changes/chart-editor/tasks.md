# Tasks — `chart-editor`

Every task is done when its **evidence** line is filled in with what was actually
measured against the running system, not with what the code appears to do.

## 1. The editor model and operations (pure)

- [ ] 1.1 `chartexport/model.py`: pin the chart shape as a plain mapping —
      `{id, title, composer, style, key, minor, tempo, time, sections[], bars[]}`,
      a bar `{section, cells[], repeat, ending, final, rehearsal}`, a cell
      `{beat, chord, alternate}` — and a `blank_chart(title, key, ...)` builder.
      Save a sample as the frozen shape.
  - Evidence:
- [ ] 1.2 `chartexport/edit.py` (pure, no DOM): `set_chord`, `add_cell`,
      `move_cell`, `del_cell`, `set_key`, `set_tempo`, `set_style`, `set_time`,
      `set_section`, `set_repeat`. Each returns a new chart of the same shape.
  - Evidence:
- [ ] 1.3 A chord-symbol validator: accept `Root` + optional quality + optional
      `/Bass`, using the format's own vocabulary; refuse anything else with a
      plain message. Refuse garbage such as `''`, `'H7'`, `'7'`, `'C##7'`,
      `'<script>'`.
  - Evidence:
- [ ] 1.4 A chart-shape sanitiser: given anything, return a valid chart or raise a
      plain `ValueError` naming the field. Never a `KeyError`/`TypeError`
      traceback. Hostile ids (`../../x`) refused.
  - Evidence:

## 2. The editor UI (sheet + panel pattern)

- [ ] 2.1 A `#sh-edit` `<aside>` pane in the chart sheet, shown by `.sheet.editing`
      exactly as `#sh-solo` is shown by `.sheet.solo`; a header button toggles
      it. No new chrome, no second app.
  - Evidence:
- [ ] 2.2 A DOM chord grid in the pane: bars in rows of four, the chord in each
      cell, the section label at the start of a section, the bar number at the
      start of a row. Each cell is tappable to change/add/delete; a cell has
      left/right to move it.
  - Evidence:
- [ ] 2.3 Controls for key, tempo, style, time and sections/repeats, wired to the
      pure operations from group 1.
  - Evidence:
- [ ] 2.4 Persistence: a `charts` object store in the existing `idb` database
      (`DB.STORES`), keyed by chart id; load on open, save on every edit.
      Confirm an edit survives a reload.
  - Evidence:
- [ ] 2.5 Every edit renders immediately (no reload, no server round-trip).
  - Evidence:
- [ ] 2.6 The editor never changes the scan, player, transport, transpose or
      annotations when it is closed.
  - Evidence:

## 3. The exports

- [ ] 3.1 `chartexport/irealb.py`: encode a chart model to an `irealb://` URL —
      the field list in order, the three substitutions (`'   '`→`XyQ`, `' |'`→`LZ`,
      `'| x'`→`Kcl`), the self-inverse 50-char block shuffle, the sentinel, RFC
      3986 percent encoding. Prove it against the format's own reference data:
      encode a chart the reference data contains and confirm the music field is
      **byte-identical** to the reference encoding.
  - Evidence:
- [ ] 3.2 `chartexport/midi.py`: a Standard MIDI File (format 1) from the grid —
      one-measure count-in first, then parts, with tempo/time/key meta events.
      Deterministic for a fixed seed: export twice, assert byte-identical.
  - Evidence:
- [ ] 3.3 `chartexport/musicxml.py`: MusicXML 3.1 `score-partwise` — title, key
      fifths, time, and per bar a `harmony` chord with a stemless whole note.
      Parses as XML; renders in the vendored OpenSheetMusicDisplay.
  - Evidence:
- [ ] 3.4 `chartexport/setlist.py`: plain text, one tune per line with title, key
      and tempo (and composer when present). Unicode titles survive.
  - Evidence:
- [ ] 3.5 `chartexport/audio.py` + a route: serve the tune's band track **when
      present**, with its own content type; refuse plainly and never return a
      stub when it is absent.
  - Evidence:
- [ ] 3.6 Server routes `POST /api/chart/export/{fmt}` (json body = the chart),
      one per format, returning the bytes with the right content type and a
      filename; and `GET /api/band/{tune}/audio` for the audio case.
  - Evidence:
- [ ] 3.7 Adversarial: an export with an empty chart, a huge grid (192 bars), a
      chart with `None`/wrong-typed fields, and (for the URL export) a re-decode
      of the produced URL. Each either works or refuses plainly; none raises a
      traceback.
  - Evidence:

## 4. Coach tools

- [ ] 4.1 Add `COACH_TOOLS` entries and matching `window.Coach.act` cases:
      `read_chart_grid`, `edit_chord`, `set_chart_key`, `set_chart_feel`,
      `edit_section`, `export_chart`. Keep the two lists in exact agreement.
  - Evidence:
- [ ] 4.2 Update the tool-count assertion in `test_app.py` to the new count and
      assert the new names are present and the two lists agree in count.
  - Evidence:

## 5. Verification

- [ ] 5.1 `test_app.py` extended: the editor operations, the chord validator, the
      shape sanitiser, each of the five exports (magic bytes / parse), the empty
      chart, the band-track present and absent cases, the hostile id. Must print
      `ALL PASS` with the launchd keys exported.
  - Evidence:
- [ ] 5.2 Real smoke test end to end: run the spare server, edit a chart over
      HTTP, export it five ways, re-import the `irealb://` URL, and check each
      file's magic bytes and size.
  - Evidence:
- [ ] 5.3 Browser suite at 402×874 (phone) and 1280×800 (desktop): open the
      editor, make every kind of edit, export each format, reload and confirm the
      edit persisted, with `errs: []` at both sizes.
  - Evidence:
- [ ] 5.4 `openspec validate chart-editor --strict` → valid.
  - Evidence:
- [ ] 5.5 A written `VERIFICATION.md`: what was proved, on what platform, and
      what was **not** — naming the fixture provenance and the fact that vendor
      files are test data only and are never shipped.
  - Evidence:
