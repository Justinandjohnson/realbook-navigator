#!/opt/homebrew/bin/python3
"""Replay the chart-edition collision through the public coach endpoints."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import fitz
from fastapi.testclient import TestClient


APP = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "coach_blue_bossa_chart.json"


def main():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    # The scanner thread the importer starts can recreate a directory between
# rmtree's readdir and its rmdir, so a disposable temp dir must not fail the test.
    with TemporaryDirectory(prefix="realbook-chart-replay-",
                            ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        for filename, item in fixture["files"].items():
            path = root / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            if "page_count" in item:
                with fitz.open() as pdf:
                    for _ in range(item["page_count"]):
                        pdf.new_page()
                    pdf.save(path)
            else:
                path.write_text(json.dumps(item["data"]), encoding="utf-8")

        homes = {"HOME": root, "EB": root / "RealBook-Eb", "BOOKS": root / "RealBook-All",
                 "LIBRARY": root / "Library", "EXERCISES": root / "Exercises"}
        for name in ("CACHE", "AUDIO", "SOLO", "ISOLATE", "LISTEN", "BAND", "DRILLS", "CHARTS", "GRID"):
            homes[name] = root / name.lower()
        os.environ.update({f"REALBOOK_{name}": str(path) for name, path in homes.items()})
        os.environ["REALBOOK_SENTRY_DSN"] = ""
        sys.path.insert(0, str(APP))
        import server

        with TestClient(server.app) as client:
            original = client.get("/api/harmony/rb1/64").json()
            assert (original["title"], original["key"]) == ("BODY AND SOUL", "D flat"), original

            params = {"instrument": "C", "title": "BLUE BOSSA"}
            response = client.get("/api/changes/rb1/64", params=params)
            changes = response.json()
            assert response.status_code == 200 and changes["page_read"] == 56, changes
            assert changes["written_key"] == "C minor", changes

            response = client.get("/api/songplan", params={**params, "book": "rb1", "page": 64, "part": "1-4"})
            plan = response.json()
            assert response.status_code == 200 and plan["key"] == "C minor", plan
            evidence = plan["chart_evidence"]
            assert evidence["page_read"] == 56 and evidence["title"].upper() == "BLUE BOSSA", evidence
            assert evidence["source_edition"] == "Eb" and evidence["written_edition"] == "C", evidence
            assert evidence["bar_aligned"] is False, evidence
            assert not plan["concepts"], plan

            wrong_plan = client.get("/api/songplan", params={
                "title": "BODY AND SOUL", "instrument": "C", "book": "rb1", "page": 64,
            })
            assert wrong_plan.status_code == 404, wrong_plan.text
            for endpoint in ("changes", "grid"):
                mismatch = client.get(f"/api/{endpoint}/rb1/64", params={**params, "instrument": "Eb"})
                assert mismatch.status_code == 422, (endpoint, mismatch.text)
    print("Chart replay: resolved Blue Bossa to E-flat source p56, rejected the colliding p64 record.")


if __name__ == "__main__":
    main()
