# Verification

## What the audits found, and what was done

| Finding | Severity | Disposition |
|---|---|---|
| `book` query param reached `harmony_ai/<book>.json` unvalidated | BLOCKER | Fixed in `_harmony_book()`; 404 for a traversal attempt |
| Budget excluded `_learner_brief()` (live body 52 357 of 52 000) | MAJOR | Fixed: brief counted, instructions trimmed to 51 987 |
| `#ply` `display:none` with no rule revealing it | BLOCKER (player) | Fixed: `.sheet.can-play .ply{display:flex}`, `#ply` in the floor |
| `list_creators` printed `undefined` counts | MAJOR | Fixed: ints from the server used directly |
| Search threw on any API failure | MAJOR | Fixed: `ok` + array check, one sentence |
| `#chips` listener accumulated per horn change | MAJOR | Fixed: wired once via `dataset.wired` |
| Provider error body echoed to the browser | MINOR | Fixed: logged via `_log`, one sentence returned |
| Corrupt learner/terms store answered 500 | MINOR | Fixed: `(ValueError, TypeError)` and non-dict guard |
| `getUserMedia` re-opened every turn | performance | Fixed: `warmMic()` on pointerdown, 20 s grace |
| Ad-hoc signature, not notarised | BLOCKER (distribution) | **Not fixed** - see below |
| Unbounded take dirs, full scans, blocking work in async handlers | MAJOR | **Not fixed** - see below |

## Measured

- `len(COACH_INSTRUCTIONS) + len(json.dumps(catalog.as_realtime("voice"))) + len(_learner_brief())`
  = **51 987 of 52 000** with a saved checkpoint (`brief` 194 chars).
- `GET /api/practice/plan?book=../../etc/passwd` → **404**, one sentence, no traceback.
- `GET /api/practice/plan?book=rb1&page=56` → **200**, five picks, key A minor.
- `test_app.py` → **ALL PASS**, 0 FAIL, **65** coach tools.
- Packaged window on :8910 and LaunchAgent on :8900 both report **0.10.26**.

## What was NOT proved

- **Ten turns of real speech with the warm microphone.** The probe path could not
  open a second Chromium with a fake device, so what is proven is that the stream
  is requested on `pointerdown` and reused, not that a human hears the reply sooner.
- **The `semantic_vad` / `eagerness` tuning experiment.** Measured only on paper;
  no code change was made, because a wrong VAD splits a sentence (as 300 ms did).
- **Audible sound** of the player transport - the browser was driven without
  audio output.
- **Notarisation.** The bundle is still ad-hoc/linker-signed and `spctl` rejects it;
  that needs a Developer ID and `notarytool`, which are not on this machine.
- **Take-directory pruning and threadpool moves.** Both are real MAJOR findings and
  neither is done: pruning needs a policy the player sets, and the blocking calls
  need a worker thread per route.
- **Every window size.** 1440x900 and 402x874 were measured; nothing between.
- **A fresh clone.** The book corpus and `Library/library.db` are gitignored, so the
  suite still needs the player's library to run.

## The second pass (v0.10.27)

Driving the packaged 0.10.26 build found that the path guard was not enough by
itself: `_harmony_book()` refused the unknown book, but `_practice_plan()` caught
that refusal and answered **200** with a warm-up plan, so
`?book=../../etc/passwd` still looked like a book that exists. No file outside the
harmony directory was opened at any point, but the answer was wrong.

`_practice_plan()` now raises **404** for a book that is not on the shelf, before
anything is read, and the suite asserts that exact request. Measured on the
packaged 0.10.27: traversal **404**, `rb1&page=56` **200** with five picks.

Also measured on 0.10.26: `list_creators` now returns integer `tunes` (25 for John
Coltrane) and integer `books` (0 - no shelf page credits him as its author, which
is honest data, not a formatting fault).

## The third pass (v0.10.28)

Two MAJOR findings are fixed in code:

- **One player's upload no longer stops another player's chart.** Twelve
  `await asyncio.to_thread(...)` sites now carry the file writes (audio, band,
  isolate and listen uploads, the three take records each, the band meta) and the
  band arrange, off the loop. The four calls that run inside the sync workers
  `_isolate_run`/`_listen_run` stay plain calls - they were already off the loop,
  and awaiting there is a SyntaxError (measured: `'await' outside async function`
  at :3783, caught by the suite before release).
- **`_newest_take()` stats before it parses.** `os.scandir` + `st_mtime_ns` sorted
  newest first, returning the first record that matches the states and the horn,
  instead of json-loading all 6 388 takes. The 404 sentence is unchanged.

Measured after the fix: suite **ALL PASS**, 65 coach tools, packaged 0.10.28
answer `version 0.10.28`, chart 200, plan 5 picks, traversal 404.

Still NOT done, and still named as such: notarisation, take-dir pruning,
front-end micro-aria fixes, fresh-clone reproducibility.

## The fourth pass (v0.10.29)

The front-end minors and the release line, all fixed and guarded:

- **The talk and record buttons are honest to a screen reader.** Both carry
  `aria-pressed` and an `aria-label` that changes with the visible word -
  "Start listening" / "Listening - tap to stop" / "Coach is replying…" on `#vtalk`,
  "Record this take" / "Stop recording" on `#vrec` - and `resetLabel()` puts the
  talk button back when the turn ends.
- **A link is only a link if it is http(s).** `href="${l.url}"` was unescaped, so a
  javascript: or data: URL from a provider or a model could become a click;
  links are filtered and escaped now, and the fingering `alt` (built from a note
  name that may come back from a failed read) is escaped too.
- **A short window is not forced to overlap.** FitMusic's floor is 120 px, not 240,
  so a 555 px-tall window no longer gets a minimum taller than the room it has.
- **The practice pane takes the floor it was measured against** on a phone, instead
  of a hardcoded 152 px that assumed the dock and the strip were both there.
- **The release line prints `git push origin HEAD:master`**, the command that is
  right for this checkout, and `visual.py`'s "pictuues" typo is gone.

Eight new guards. Suite **ALL PASS**, 65 coach tools, packaged 0.10.29.

Still NOT done, unchanged: notarisation (no Developer ID on this machine),
take-dir pruning, fresh-clone reproducibility.

## The third pass (v0.10.30)

`_prune_takes(folder, keep=TAKE_KEEP)` now runs after every saved take. It stats the
folder once, orders the take **stems** (a take is a `.json` + `.wav` pair) newest
first, and unlinks both files of every stem past `keep = 400`. Only names matching
the 16-hex take id are ever touched, so nothing else in the folder can be lost.

Measured: a temp folder with three takes plus one unrelated file, `keep=2` →
`removed 1`, the two newest pairs intact, the oldest pair gone with both suffixes,
`notes.txt` untouched. `solo_takes/` had reached 6 388 files / 1.8 GB with nothing
pruning it; it is now bounded without asking the player.

Not done: pruning is per-save, so an existing over-sized folder shrinks only as new
takes arrive; no one-off sweep was run over the player's own takes.

## Notarisation (v0.11.1) — closed

The release now signs and notarises, and Gatekeeper is a hard gate that stops the
release rather than a note in this file. Measured on the shipped 0.11.1:

- `codesign -dv` — `Identifier=com.jjohnson.realbook`, `flags=0x10000(runtime)`,
  `Authority=Developer ID Application: Justin Johnson (5B3C6B525H)`, timestamped.
- `spctl -a -vvv -t exec "/Applications/RealBook Navigator.app"` — `accepted`,
  `source=Notarized Developer ID`.
- The disk image: `stapler validate` passes and `spctl -t open` says `accepted`,
  `source=Notarized Developer ID`.
- A copy carrying a real `com.apple.quarantine` attribute (Safari provenance) is
  also `accepted`, which is the case that matters on someone else's Mac.

Signing is inside-out (sidecar with `entitlements.sidecar.plist`, then the app with
`entitlements.app.plist`), hardened runtime on both, and the DMG is rebuilt from the
stapled app rather than reusing Tauri's, because a ticket stapled to the app cannot
be stapled to a disk image that already contains it.

What remains unverified: a genuine second Mac with no developer account signed in.
The quarantine check above is the closest this machine can produce.
