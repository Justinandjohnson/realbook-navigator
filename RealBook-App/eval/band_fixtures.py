"""The tiny fixture chart the band tests are built on.

This is **our own test data**, not a vendor chart: a plain twelve-bar blues in F with a
bar of two chords (to exercise a mid-bar change) and a flagged final bar (to exercise a
fill). It is written in the `songbook` bar-gridded shape so the engine can be tested
against that interface without `songbook`'s code existing on this branch.

The same fixture is written to ``eval/fixtures/blues_f.json`` for the browser test.
"""

import json
import os

# A twelve-bar blues in F. Bars 9-10 are the quick change to Bb7, bar 12 turns around.
BLUES_F = {
    "title": "Blues in F (fixture)",
    "composer": "test data",
    "key": "F",
    "minor": False,
    "style": "swing-medium",
    "tempo": 160,
    "time": 4,
    "sections": [{"label": "A", "bar": 1}],
    "bars": [
        {"section": "A", "rehearsal": "A", "cells": [{"beat": 1, "chord": "F7"}]},
        {"section": "A", "cells": [{"beat": 1, "chord": "Bb7"}, {"beat": 3, "chord": "F7"}]},
        {"section": "A", "cells": [{"beat": 1, "chord": "F7"}]},
        {"section": "A", "cells": [{"beat": 1, "chord": "F7"}, {"beat": 3, "chord": "Bb7"}]},
        {"section": "A", "cells": [{"beat": 1, "chord": "Bb7"}]},
        {"section": "A", "cells": [{"beat": 1, "chord": "Bb7"}]},
        {"section": "A", "cells": [{"beat": 1, "chord": "F7"}]},
        {"section": "A", "cells": [{"beat": 1, "chord": "D7"}, {"beat": 3, "chord": "Gm7"}]},
        {"section": "A", "cells": [{"beat": 1, "chord": "C7"}]},
        {"section": "A", "cells": [{"beat": 1, "chord": "F7"}]},
        {"section": "A", "cells": [{"beat": 1, "chord": "D7"}]},
        {"section": "A", "final": True, "cells": [{"beat": 1, "chord": "C7"},
                                                   {"beat": 3, "chord": "F7"}]},
    ],
}

# A short stand-in for a tune with an unknown token, to exercise the skip path.
WITH_UNKNOWN = {
    "title": "Unknown token (fixture)", "key": "C", "minor": False,
    "style": "bossa", "tempo": 140, "time": 4,
    "bars": [
        {"cells": [{"beat": 1, "chord": "Cmaj7"}]},
        {"cells": [{"beat": 1, "chord": "%%not-a-chord%%"}]},
        {"cells": [{"beat": 1, "chord": "A7alt"}, {"beat": 3, "chord": "Dm7"}]},
        {"final": True, "cells": [{"beat": 1, "chord": "G7"}]},
    ],
}

FIXTURE_PATH = os.path.join(os.path.dirname(__file__), "fixtures", "blues_f.json")


def write_fixture():
    os.makedirs(os.path.dirname(FIXTURE_PATH), exist_ok=True)
    with open(FIXTURE_PATH, "w") as fh:
        json.dump(BLUES_F, fh, indent=2)
    return FIXTURE_PATH


if __name__ == "__main__":
    print(write_fixture())
