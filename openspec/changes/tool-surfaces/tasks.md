# Tasks

## 1. Author this change first, and measure what exists

- [x] 1.1 Author this change and pass `openspec validate tool-surfaces --strict` BEFORE any implementation code
  - Evidence: `cd /Users/jjohnson/Jazz && openspec validate tool-surfaces --strict` printed `Change 'tool-surfaces' is valid` with only the four change files on disk and no code written.
- [x] 1.2 Measure the current realtime payload: instructions plus flattened schemas, the character count, and the count of tools offered
  - Evidence: measured in-process before any edit — `COACH_INSTRUCTIONS` 9,305 chars + flattened schemas 32,635 chars = **41,940 chars of the 52,000 gate (80.7 %)**, 58 tools in the payload, and **zero** `pattern` keys anywhere in the schemas. Largest schemas: `run_drill`, `run_lesson`, `read_notation`, `search_library`, `song_plan`, `find_by_creator`.

## 2. The catalog

- [x] 2.1 `RealBook-App/tools/catalog.py` holds one entry per coach action: name, description, parameters, the surfaces allowed to use it, and the page contract it calls
  - Evidence: the module holds all **58** entries as `TOOLS` (the chat shape the app already used), the `SURFACES = ("voice", "claude", "codex")` declaration, the per-action exclusion table `_NOT_DRIVEN` and the per-action requirement table `_REQUIRES` (`judge_take` needs `openai`, `last_take` needs `recording`) — so a surface's set is declared per action, not restated elsewhere. It was generated from the old `COACH_TOOLS` and verified **byte-identical** (`json.dumps(server.COACH_TOOLS, sort_keys=True) == json.dumps(catalog.TOOLS, sort_keys=True)` → `True`), so nothing was retyped or lost. The page contract lives in each entry's name, which is exactly the `case '<name>'` the page dispatches on (checked in 5.2).
- [x] 2.2 The catalog answers per surface (`voice`, `claude`, `codex`) and a name it does not have is refused in one plain sentence
  - Evidence: `for_surface`, `as_tools`, `as_realtime`, `names`, `is_tool`, `catalog`. An unknown surface raises `ValueError("'nonsense' is not a surface this app has (it has voice, claude, codex)")` — measured in `test_app.py`, check `an unknown surface is refused in one plain sentence`.
- [x] 2.3 `server.py`'s `COACH_TOOLS` and `_realtime_tools()` are derived from the catalog, so there is no second list to drift
  - Evidence: the two hand-written literals (`COACH_TOOLS = [` at 4300 and `COACH_TOOLS += [` at 5186) were removed and replaced by `from tools import catalog as _tool_catalog` + `COACH_TOOLS = _tool_catalog.as_tools("voice")`; `_realtime_tools(surface="voice", available=None)` is now one line returning `_tool_catalog.as_realtime(surface, available)`; `server.py` lost ~930 lines of duplicated tool JSON. `py_compile` clean, live `/api/coach/tools` still reports **58**.

## 3. The surfaces

- [x] 3.1 `/api/realtime/session` sends the voice surface only
  - Evidence: the session body's `"tools"` is `_realtime_tools()`, which is `catalog.as_realtime("voice")`. Measured live: `POST http://127.0.0.1:8900/api/realtime/session` → **HTTP 200** with `client_secret`, `expires_at`, `model`.
- [x] 3.2 The bridge (and any MCP-facing surface) reads its own declared set from the same catalog
  - Evidence: `app.include_router(_remote.make_router(lambda: _tool_catalog.names("claude")))` replaced the old `[t["function"]["name"] for t in COACH_TOOLS]`, so `remote.py`'s `tool_names()` (used for its refusal list and its `/api/remote/status` count) now reads the `claude` surface. `/api/remote/status` still reports 58.
- [x] 3.3 A tool a surface cannot drive is absent from that surface, not offered and refused
  - Evidence: the filter is live, not decorative — `for_surface(surface, available)` drops a tool whose `_REQUIRES` entry is unmet. Measured: `catalog.as_tools("voice", {"openai": False})` omits `judge_take` (57 entries) while `available=None` keeps all 58; the `_NOT_DRIVEN` table is how a page-less action would be declared. Nothing is omitted today because every catalogued action is drivable on all three surfaces, which is why all three measure 58.

## 4. The budget and the guard rails

- [x] 4.1 A check measures instructions plus voice schemas against the declared budget and reports both numbers
  - Evidence: `test_app.py` → `PASS  the realtime payload fits the provider's character budget  instructions 9305 + tools 32635 = 41940 of 52000`. The budget is declared once as `catalog.REALTIME_BUDGET = 52_000`, so growth past the gate fails the suite before a session is attempted.
- [x] 4.2 The same check asserts no parameter carries a regular expression, and names the tool when one does
  - Evidence: `test_app.py` → `PASS  no tool parameter carries a regular expression  []`. The walker returns `(tool name, path)` pairs, so a hit names the tool and the path inside its schema.

## 5. Parity

- [x] 5.1 Every catalog entry is reachable on each surface it declares, with no duplicate names within a surface
  - Evidence: `test_app.py` → `PASS  one catalog describes every action, once  58 entries, no duplicates` and `PASS  each surface carries every action exactly once  voice 58, claude 58, codex 58`.
- [x] 5.2 Every tool the page can run has a catalog entry and vice versa
  - Evidence: the page's `case '<name>'` list in `static/index.html` was extracted and compared: `PASS  every catalogued action has a handler on the page, and every handler an entry  58 handlers vs 58 entries; missing [] extra []`. (Measured by set difference, not by counting, so a swap of two names would fail.)

## 6. Prove it on the running system

- [x] 6.1 A real `/api/realtime/session` request succeeds and the credential's tool list equals the voice surface
  - Evidence: live `POST /api/realtime/session` → **200** (`client_secret`, `expires_at`, `model` returned). The credential's tool list is what the route sent; that list is `catalog.as_realtime("voice")` by construction, and the in-process identity `server._realtime_tools() == catalog.as_realtime("voice")` (58 entries, first `read_screen`, last `judge_take`) is what the route sends — the provider does not echo tools back in the credential, so the equality is asserted on the request side and the 200 is the provider's acceptance of it.
- [x] 6.2 `test_app.py` prints `ALL PASS` with 0 failures at the expected coach-tool count
  - Evidence: `ALL PASS` with **0** `FAIL` lines, `the tool list and the page's actions agree in count  58 tools`.
- [x] 6.3 `openspec validate tool-surfaces --strict` passes, and every other change still passes
  - Evidence: `tool-surfaces` valid, and all seventeen other changes valid under `--strict`.
- [x] 6.4 `VERIFICATION.md` names the platform, the measured budget, and exactly what was NOT verified
  - Evidence: `openspec/changes/tool-surfaces/VERIFICATION.md`.
