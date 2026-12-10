# Tasks

- [ ] `wjd.py`: download with `.part`, size and `solo_info` probe, atomic replace.
- [ ] `wjd.py`: interval index (4-9), pickled beside the db, rebuilt on mtime change.
- [ ] `wjd.py`: `match(notes)` returns phrases with performer/title/bar/beat/chord/rarity.
- [ ] `audition.py`: `judge(..., corpus=...)` appends the block and guards the prompt.
- [ ] `server.py`: resolve the corpus for a take, pass it to the judge, store `corpus`.
- [ ] `server.py`: `/api/solo/result` exposes the corpus block; `GET /api/wjd/status`.
- [ ] `static/index.html`: one sentence on the take card.
- [ ] `tools/catalog.py`: `match_licks` on the coach menu.
- [ ] `README.md`: ODbL attribution.
- [ ] Guards: download probe, no fake match when missing, block is in the prompt, no notes invented.
- [ ] Real run: build the index from the real database and match a real take.
