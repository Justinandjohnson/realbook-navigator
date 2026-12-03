"""Local learner selection and per-instrument practice checkpoints."""

import json
import os
from tempfile import NamedTemporaryFile
from threading import Lock


INSTRUMENTS = {
    "alto_sax": ("Alto saxophone", "Eb", "treble", -9),
    "tenor_sax": ("Tenor saxophone", "Bb", "treble", -14),
    "soprano_sax": ("Soprano saxophone", "Bb", "treble", -2),
    "baritone_sax": ("Baritone saxophone", "Eb", "treble", -21),
    "trumpet": ("Trumpet (B♭)", "Bb", "treble", -2),
    "clarinet": ("Clarinet (B♭)", "Bb", "treble", -2),
    "trombone": ("Trombone", "BassClef", "bass", 0),
    "flute": ("Flute", "C", "treble", 0),
    "piano": ("Piano", "C", "treble", 0),
    "guitar": ("Guitar", "C", "treble", -12),
    "bass": ("Bass", "BassClef", "bass", -12),
}

_LOCK = Lock()


class LearnerStore:
    def __init__(self, root):
        self.path = root / "coach_learner.json"

    def _read(self):
        try:
            with self.path.open(encoding="utf-8") as stream:
                return json.load(stream)
        except FileNotFoundError:
            return {"active_instrument": None, "checkpoints": {}}
        except (ValueError, TypeError):
            # a truncated or hand-edited file must not turn the whole app into a
            # 500: the learner starts over rather than the page dying
            return {"active_instrument": None, "checkpoints": {}}

    def _write(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.path.parent, delete=False
        ) as stream:
            temporary = stream.name
            try:
                json.dump(state, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
                stream.close()
                os.replace(temporary, self.path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)

    @staticmethod
    def _response(state):
        active = state["active_instrument"]
        return {
            "active_instrument": active,
            "instruments": [
                {"id": key, "label": label, "edition": edition,
                 "clef": clef, "sounding_offset": offset}
                for key, (label, edition, clef, offset) in INSTRUMENTS.items()
            ],
            "checkpoint": state["checkpoints"].get(active),
        }

    def read(self):
        with _LOCK:
            return self._response(self._read())

    def update(self, instrument, checkpoint=None):
        with _LOCK:
            state = self._read()
            state["active_instrument"] = instrument
            if checkpoint is not None:
                state["checkpoints"][instrument] = checkpoint
            self._write(state)
            return self._response(state)
