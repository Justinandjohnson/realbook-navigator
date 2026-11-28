#!/opt/homebrew/bin/python3
"""Exercise coach learner persistence through the app's public HTTP routes."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


APP = Path(__file__).resolve().parents[1]
ROUTE = "/api/coach/learner"
ALTO = {"level": 2, "next_step": "Play the written G major scale."}
TENOR = {"level": 3, "next_step": "Practice II–V–I in written D."}


def assert_learner(response, instrument, checkpoint):
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["active_instrument"] == instrument, body
    assert body["checkpoint"] == checkpoint, body
    return body


def run_worker(phase):
    sys.path.insert(0, str(APP))
    from fastapi.testclient import TestClient
    import server

    store = Path(os.environ["REALBOOK_HOME"]) / "coach_learner.json"
    with TestClient(server.app) as client:
        if phase == "write":
            body = assert_learner(client.get(ROUTE), None, None)
            profiles = {p["id"]: p for p in body["instruments"]}
            assert profiles["alto_sax"]["edition"] == "Eb", profiles
            assert profiles["tenor_sax"]["edition"] == "Bb", profiles
            assert profiles["tenor_sax"]["sounding_offset"] == -14, profiles
            assert profiles["soprano_sax"]["sounding_offset"] == -2, profiles
            assert not store.exists()
            assert_learner(client.put(ROUTE, json={"instrument": "alto_sax", **ALTO}),
                           "alto_sax", ALTO)
            assert_learner(client.put(ROUTE, json={"instrument": "tenor_sax"}),
                           "tenor_sax", None)
            assert_learner(client.put(ROUTE, json={"instrument": "tenor_sax", **TENOR}),
                           "tenor_sax", TENOR)

            saved = store.read_bytes()
            assert json.loads(saved) == {"active_instrument": "tenor_sax",
                                        "checkpoints": {"alto_sax": ALTO, "tenor_sax": TENOR}}
            for invalid in (
                {"instrument": "unknown"},
                {"instrument": "alto_sax", "level": 2},
                {"instrument": "alto_sax", "level": 0, "next_step": "Out of range"},
                {"instrument": "alto_sax", "level": 2, "next_step": "   "},
            ):
                response = client.put(ROUTE, json=invalid)
                assert response.status_code == 422, (invalid, response.text)
            assert store.read_bytes() == saved
            assert_learner(client.get(ROUTE), "tenor_sax", TENOR)
        else:
            assert_learner(client.get(ROUTE), "tenor_sax", TENOR)
            assert_learner(client.put(ROUTE, json={"instrument": "soprano_sax"}),
                           "soprano_sax", None)
            assert_learner(client.put(ROUTE, json={"instrument": "alto_sax"}),
                           "alto_sax", ALTO)
            assert_learner(client.put(ROUTE, json={"instrument": "tenor_sax"}),
                           "tenor_sax", TENOR)


def main():
    with TemporaryDirectory(prefix="realbook-coach-") as tmp:
        env = dict(os.environ, REALBOOK_HOME=tmp, REALBOOK_SENTRY_DSN="")
        for directory in ("CACHE", "AUDIO", "SOLO", "ISOLATE", "LISTEN", "BAND", "DRILLS", "CHARTS"):
            env[f"REALBOOK_{directory}"] = str(Path(tmp) / directory.lower())
        for phase in ("write", "restore"):
            subprocess.run([sys.executable, __file__, phase], env=env, check=True)
    print("Learner checkpoints persist across app processes and stay independent by instrument.")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_worker(sys.argv[1])
    else:
        main()
