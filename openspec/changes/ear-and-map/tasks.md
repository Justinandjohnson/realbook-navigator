# Tasks

## 1. The ear

- [x] 1.1 `audition.py` sends the recording to `gpt-audio` with the tune's context
  - Evidence: a real request with a 22 050 Hz WAV returned HTTP 200; the real take in `_SOLO` was judged in 2.0–2.5 s by `gpt-audio-2025-08-28`
- [x] 1.2 A refusal is one plain sentence, never an invented verdict
  - Evidence: no take → 404 plain sentence; missing key → 503 plain sentence; a failed service is retried once, then refused
- [x] 1.3 The verdict is stored on the take
  - Evidence: the take's JSON gained `audition` and `audition_at`

## 2. The route and the coach

- [x] 2.1 `POST /api/audition/judge` judges the newest take or one by id
  - Evidence: `{}` → 200 with `heard`/`verdict` for the AUTUMN IN NEW YORK take
- [x] 2.2 The coach gains `judge_take` and its instructions say what it can hear
  - Evidence: 58 tools; `test_app.py` ALL PASS, 0 FAIL
- [x] 2.3 The Solo pane judges and shows the verdict
  - Evidence: 402×874 browser — `status 200`, verdict rendered, `errs: []`

## 3. The map

- [x] 3.1 `GET /api/map` serves the directory
  - Evidence: 7 sections, 21 items, HTTP 200
- [x] 3.2 🗺 and `?` open it, Escape closes it
  - Evidence: 1280×800 browser — 7 groups, 21 items, closed on Escape, `errs: []`
- [x] 3.3 `MAP.md` mirrors it
  - Evidence: `MAP.md` written from the same list

## 4. Verification

- [x] 4.1 `openspec validate ear-and-map --strict`
  - Evidence: valid
- [x] 4.2 `test_app.py` ALL PASS
  - Evidence: ALL PASS, 0 FAIL, 58 coach tools
