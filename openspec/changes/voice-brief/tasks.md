# Tasks

## 1. The `brief_page` coach tool

- [x] 1.1 Add a `brief_page` entry to `COACH_TOOLS` in `RealBook-App/server.py` describing a short spoken briefing of the open page, and verify `COACH_TOOLS` now holds 42 tools and `_realtime_tools()` flattens the new one into the Realtime shape
  - Verified: `COACH_TOOLS` holds 42 names including `brief_page`, and `_realtime_tools()` returns 42 with the Realtime shape (`name`, `description`, `parameters`, `type`). A captured `POST /api/realtime/session` payload (urlopen stubbed) carried 42 tools including `brief_page`.
- [x] 1.2 Implement `case 'brief_page'` in `window.Coach.act` in `RealBook-App/static/index.html`: build the briefing from `coachState()` plus the machine-read changes (`/api/harmony`), the coach's written tune notes (the curriculum guide, for the form), the practice log, the page's annotations and the transport, and return both the fields and a one-line `brief`. Verify in a browser that opening a tune and calling `window.Coach.act('brief_page', {})` returns the tune, key, what the chart shows and the practice state, and that with nothing open it says so plainly
  - Verified in Playwright against the worktree server on port 8913: `open_tune('Blue Bossa')` then `brief_page` returned `{tune:'BLUE BOSSA', key:'C minor', form:'16-bar bossa', chart:{book:'Real Book Vol 1', printed_page:49, changes_read:13}, practice:{streak:0, notes_on_page:0,…}, brief:"You're on BLUE BOSSA, in C minor, 16-bar bossa — Real Book Vol 1, page 49. The changes are read off the page."}`. `Autumn Leaves` returned key `E`, form `32-bar AABC`, 25 changes. With nothing open it returned `ok:false` and "There is nothing open to read yet…". The practice-book-page and scale branches were exercised too (`open_exercise`, `open_scale`), each returning the right `page_kind` and brief.
- [x] 1.3 Verify the server list and the client list still agree both ways: `curl /api/coach/tools` names 42 tools and `comm` against the `case '...'` cases in `index.html` is empty in both directions
  - Verified: a set-diff of the server names against `case '...'` in `index.html` is empty both ways (42 = 42); `curl /api/coach/tools` on the spare-port server reported 42 tools with `brief_page` present.

## 2. The coach knows how to brief

- [x] 2.1 Add a "BRIEFING THE PAGE" section to `COACH_INSTRUCTIONS` in `RealBook-App/server.py` telling the coach to call `brief_page` when the player asks to be briefed or taps the control, to speak it in one to three sentences in a musician's voice, never to read the changes or the fields aloud, and to say plainly when nothing is open. Verify the section is present in the payload `POST /api/realtime/session` builds and that the existing sections are unchanged
  - Verified from a captured `POST /api/realtime/session` payload: `instructions` contains `BRIEFING THE PAGE`, and the existing `HOW YOU TEACH`, `PLAYING, SLOWING DOWN AND LOOPING` and `MARKING UP THE PAGE` sections are all still present and unchanged.

## 3. The "Read me this page" control

- [x] 3.1 Add a small "Read me this page" control to the voice dock in `RealBook-App/static/index.html` that asks the coach to brief the page through the existing realtime session (no new transport, microphone gate untouched), with a plain message when the session cannot be started. Verify in a browser that the control exists, that tapping it dispatches through the existing session, and that it does not open the microphone
  - Verified in Playwright with the WebRTC transport stubbed so the session "opens": the `#vbrief` control exists, is visible and reads "Read me this page"; a click produced exactly two frames on the existing data channel — `{"type":"conversation.item.create", item:{role:'user', content:[{type:'input_text', text:'Read me this page.'}]}}` then `{"type":"response.create"}` — and the fake mic track's `enabled` stayed `false` afterwards, so the microphone gate was never opened.

## 4. Tests

- [x] 4.1 Update `RealBook-App/test_app.py`: change the coach tool-count assertion from 41 to 42 and add a check that `brief_page` is in the tool list. Verify the suite prints `ALL PASS` with the live environment exported
  - Verified: `test_app.py` prints `ALL PASS` with `REALBOOK_HOME`, `OPENAI_API_KEY` and `OPENROUTER_API_KEY` exported from the launchd plist; the new lines read `PASS  GET /api/coach/tools  42 tools` and `PASS  the coach can brief the page that is open`. (The tool list and the audio-folder path in the test were also made relative to the file, so the worktree's copy is the one tested; no live secret appeared in the log.)
