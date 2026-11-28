#!/opt/homebrew/bin/python3
"""Integration check of saved drill measurements using the synthetic solo WAV."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.parse import quote

import solo_test_signal


APP = Path(__file__).resolve().parents[1]
MEASUREMENTS = {
    "instrument": "piano", "pitch_basis": "concert", "target_count": 3,
    "matched_count": 1, "uncertain_count": 1,
    "observations": [
        {"target_index": 0, "expected_midi": 65, "observed_midi": 65, "elapsed_ms": 210, "correct": True},
        {"target_index": 1, "expected_midi": 69, "observed_midi": 67, "elapsed_ms": 720, "correct": False},
        {"target_index": 2, "expected_midi": 70, "observed_midi": None, "elapsed_ms": 1500, "correct": None},
    ],
}


def upload(client, wav, measurements):
    meta = {"tune": "Live drill integration", "instrument": "C", "mode": "time",
            "tempo": 120, "beats": 4, "live_practice": measurements}
    return client.post("/api/solo/start", content=wav,
                       headers={"X-Solo-Meta": quote(json.dumps(meta), safe="")})


def wait_for_take(client, take_id, outcome="done"):
    limit = time.monotonic() + 30
    while time.monotonic() < limit:
        response = client.get(f"/api/solo/status/{take_id}")
        assert response.status_code == 200, response.text
        status = response.json()
        if status["state"] in {"done", "error"}:
            assert status["state"] == outcome, status
            return
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for {take_id}")


def check_result(client, take_id, measurements, wav):
    response = client.get(f"/api/solo/result/{take_id}")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["state"] == "done" and result["count"] > 0, result
    assert result["live_practice"] == measurements, result
    audio = client.get(result["audio_url"])
    assert audio.status_code == 200 and audio.content == wav
    chart = client.get(result["chart_url"])
    assert chart.status_code == 200 and "<score-partwise" in chart.text


def worker(phase):
    sys.path.insert(0, str(APP))
    from fastapi.testclient import TestClient
    import server

    root = Path(os.environ["REALBOOK_HOME"])
    wav = (root / "synthetic_input.wav").read_bytes()
    identifiers = root / "take_ids.json"
    failed_wav = b"deliberately malformed WAV" * 2
    flute_measurements = {**MEASUREMENTS, "instrument": "flute"}
    with TestClient(server.app) as client:
        if phase == "record":
            invalid = upload(client, wav, {**MEASUREMENTS, "matched_count": 2})
            assert invalid.status_code == 422, invalid.text
            response = upload(client, wav, MEASUREMENTS)
            assert response.status_code == 200, response.text
            take_id = response.json()["id"]
            wait_for_take(client, take_id)
            check_result(client, take_id, MEASUREMENTS, wav)
            response = upload(client, failed_wav, flute_measurements)
            assert response.status_code == 200, response.text
            failed_id = response.json()["id"]
            wait_for_take(client, failed_id, outcome="error")
            identifiers.write_text(json.dumps([take_id, failed_id]), encoding="utf-8")
        else:
            take_id, failed_id = json.loads(identifiers.read_text(encoding="utf-8"))
            store = Path(os.environ["REALBOOK_SOLO"])
            assert {path.stem for path in store.glob("*.json")} == {take_id, failed_id}
            assert {path.stem for path in store.glob("*.wav")} == {take_id, failed_id}
            saved = json.loads((store / f"{take_id}.json").read_text(encoding="utf-8"))
            assert saved["live_practice"] == MEASUREMENTS, saved
            check_result(client, take_id, MEASUREMENTS, wav)

            piano = client.get("/api/solo/result/latest", params={"learner_instrument": "piano"})
            assert piano.status_code == 200 and piano.json()["id"] == take_id, piano.text
            flute = client.get("/api/solo/result/latest", params={"learner_instrument": "flute"})
            assert flute.status_code == 200, flute.text
            failed = flute.json()
            assert failed["id"] == failed_id and failed["state"] == "error", failed
            assert failed["live_practice"] == flute_measurements, failed
            assert client.get(failed["audio_url"]).content == failed_wav


def main():
    with TemporaryDirectory(prefix="realbook-live-practice-") as tmp:
        root = Path(tmp)
        solo_test_signal.write_wav(root / "synthetic_input.wav")
        env = dict(os.environ, REALBOOK_HOME=tmp, REALBOOK_SENTRY_DSN="")
        for directory in ("CACHE", "AUDIO", "SOLO", "ISOLATE", "LISTEN", "BAND", "DRILLS", "CHARTS"):
            env[f"REALBOOK_{directory}"] = str(root / directory.lower())
        for phase in ("record", "restore"):
            subprocess.run([sys.executable, __file__, phase], env=env, check=True)
    print("Synthetic-audio integration: recorded audio, live measurements and transcription reopened together.")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        worker(sys.argv[1])
    else:
        main()
