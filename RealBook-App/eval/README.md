# eval/ — the evaluation harnesses

Four layers, cheapest first. Run everything with `eval/run_all.sh`.

| harness | what it proves | how it runs |
|---|---|---|
| `../test_app.py` | the app's own contract suite (endpoint shapes, tool menu, plans, fingering, notation) | in-process `TestClient`, no server needed |
| `eval_api.py` | **every** HTTP endpoint answers correctly, with warm latency percentiles | httpx to a live server |
| `eval_cold.py` | the **first** (uncached) hit of every cached endpoint, plus liveness during a long job | deletes cache entries, then times the rebuild |
| `eval_tools.js` | **every coach tool** as the voice agent calls it: `window.Coach.act(name, args)` in a real browser | Playwright (webkit) |

## Why these exist

The app grew quickly: ~24 endpoints, 18 agent tools, four instruments, a
practice shelf, a text index and an OMR reader. Hand-checking does not scale and
silently-passing regressions are the norm. Each harness answers a different
question:

- **eval_api** — "is anything broken *right now*, and what got slow?"
- **eval_cold** — "what does a new user wait for?" Caches hide the real first
  render; this one measures it. It also checks that a long render does not block
  the rest of the app (uvicorn runs sync handlers in a threadpool).
- **eval_tools** — "does the *hand the model uses* work?" Endpoints can be fine
  while a tool mishandles an argument, throws, or returns a shape the model will
  misread. It also fires deliberate bad calls and requires them to fail cleanly
  rather than silently claim success.

## Running

```sh
eval/run_all.sh                     # everything, against :8900
eval/run_all.sh --help              # (no flags; use env)
BASE=http://127.0.0.1:9000 eval/run_all.sh

/opt/homebrew/bin/python3 eval/eval_api.py --reps 5 --slow 900 --json out.json
/opt/homebrew/bin/python3 eval/eval_api.py --external      # also hit OpenAI/OpenRouter
/opt/homebrew/bin/python3 eval/eval_cold.py --omr          # also settle a cold OMR conversion
node eval/eval_tools.js --headed --slow 2000
```

`--external` costs a fraction of a cent per run (it calls the real model).
Everything else is local and free.

## Exit codes

All four return non-zero when something is wrong, so they slot into a cron job
or a pre-commit hook:

```sh
eval/run_all.sh || say "RealBook eval failed"
```

## Adding a case

- **A new endpoint** → one row in `CASES` in `eval_api.py`:
  `(name, method, path, params, body, expected_status, predicate_or_None, slow_ms, external)`.
- **A new cached artefact** → one row in `cases` in `eval_cold.py`
  `(name, path, params, cache_filename, budget_ms)`.
- **A new coach tool** → one row in `CASES` in `eval_tools.js`:
  `[name, args, {expectations}]`, with `warm: true` for anything that converts on
  demand, and `soft: true` for a call that is *supposed* to be refused.

## Known, accepted costs

- `read_notation` on a page that has never been converted costs **~10–20 s**
  (homr runs a full inference pass). It is cached forever afterwards. This is by
  design (convert on demand); `eval_tools.js` grades the second call and prints
  the cold time beside it.
- A page with **no music** on it (front matter, a fingering table) is reported as
  `{ok: false, no_notation: true}` after the same ~7–10 s the first time, and is
  **remembered** so every later ask is instant. Covered by `test_app.py`.
- The turn gate and the realtime credential mint are network calls to
  OpenRouter/OpenAI: **~0.9–2.4 s**, and they only run behind `--external`.