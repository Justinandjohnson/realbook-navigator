#!/opt/homebrew/bin/python3
"""TEST-ONLY: the editor's own fixture chart, built with the editor's own edits.

This is test data. It is never shipped and no vendor file is read to build it:
it is a plain 8-bar tune written straight into the model, then edited with the
same operations the UI calls. That is deliberate - the round-trip test then
proves the writer and the reader agree on a chart the editor really produces.

Run:  /opt/homebrew/bin/python3 eval/chart_editor_fixture.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chartexport import blank_chart, model  # noqa: E402
from chartexport import edit as E  # noqa: E402


def fixture_chart():
    """An 8-bar tune: two sections, a repeat, an ending, an alternate chord."""
    c = blank_chart(title="Rue de la Paix", key="Eb", tempo=138,
                    style="Medium Swing", time=(4, 4), bars=8)
    # A: | C-7 F7 | Bb^7   | C-7 F7 | Bb^7  (G7) |
    c = E.add_cell(c, 1, "C-7", at=1)
    c = E.add_cell(c, 1, "F7", at=2)
    c = E.add_cell(c, 2, "Bb^7")
    c = E.add_cell(c, 3, "C-7", at=1)
    c = E.add_cell(c, 3, "F7", at=2)
    c = E.add_cell(c, 4, "Bb^7", at=1)
    c = E.set_alternate(c, 4, 1, "G7")
    # B: | Ebmaj7 | Ab7 | G-7 C7 | F-7 Bb7 |
    c = E.set_section(c, 5, "B")
    c = E.add_cell(c, 5, "Eb^7")
    c = E.add_cell(c, 6, "Ab7")
    c = E.add_cell(c, 7, "G-7", at=1)
    c = E.add_cell(c, 7, "C7", at=2)
    c = E.add_cell(c, 8, "F-7", at=1)
    c = E.add_cell(c, 8, "Bb7", at=2)
    c = E.set_repeat(c, 1, "open")
    c = E.set_repeat(c, 4, "close")
    c = E.set_final(c, 8, True)
    return model.normalise(c)


def unicode_chart():
    """A chart whose title and composer carry non-Latin and accented text."""
    c = blank_chart(title="Caf\u00e9 \u00c0 Gogo \u3086\u3046\u306a\u308a",
                    key="F#", tempo=96, style="Bossa", time=(4, 4), bars=4)
    c = model.normalise(c)
    c = E.set_composer(c, "M\u00fcller J\u00f6rg")
    c = E.add_cell(c, 1, "F#^7")
    c = E.add_cell(c, 2, "G#7")
    c = E.add_cell(c, 3, "C#-7")
    c = E.add_cell(c, 4, "F#^7")
    c = E.set_final(c, 4, True)
    return model.normalise(c)


def huge_chart(bars=192):
    """The format's maximum grid: 192 bars, one chord each."""
    c = blank_chart(title="The Whole Grid", key="C", tempo=200, bars=bars)
    for i in range(1, bars + 1):
        c = E.add_cell(c, i, "C^7" if i % 2 else "F^7")
    return model.normalise(c)


def all_fixtures():
    return {"fixture": fixture_chart(), "unicode": unicode_chart(),
            "huge": huge_chart(), "blank": model.normalise(blank_chart())}


if __name__ == "__main__":
    import json
    for name, chart in all_fixtures().items():
        print(f"{name}: {len(chart['bars'])} bars, key {chart['key']}"
              f"{'m' if chart['minor'] else ''}, {chart['tempo']} bpm,"
              f" {chart['style']}, sections {[s['letter'] for s in chart['sections']]}")
    print(json.dumps(fixture_chart(), indent=1)[:400])
