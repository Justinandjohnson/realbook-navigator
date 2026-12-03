# Proposal

## Why

The five read-only audits of v0.10.25 found a security hole the app shipped with,
a character budget that was not counting what is actually sent, a player bar that
could never be seen, and a cluster of small failures that each end in a dead end
for the player. This change is the production pass: every finding either fixed
with a real guard or named plainly as not proved.

## What Changes

- **A book name from the query string is checked before it becomes a path.** The
  harmony read joined `book` straight into `harmony_ai/<book>.json`, so
  `?book=../../…` walked out of the directory.
- **The realtime character budget counts the learner brief.** The brief rides on
  every turn; the guard counted only the instructions and the tools, and the live
  body measured 52 357 against a 52 000 cap. The instructions were trimmed (never
  the cap) and the check now measures instructions + tools + brief, at runtime
  before posting as well as in the suite.
- **The player transport can be seen.** `.ply` was `display:none` with no rule
  ever revealing it, so a recorded take had no transport at all. It is now shown
  when a take is on the strand, and the music is fitted above it too.
- **Small dead ends closed**: creator counts no longer print `undefined`, a failed
  search says so instead of throwing, the book chips are wired once instead of on
  every horn change, provider error bodies are logged and never echoed, and a
  corrupt learner or term store starts over instead of returning 500.
- **The microphone is warmed on pointerdown and kept warm** for one grace period,
  so the next turn does not re-open the device in front of the first word.

## Capabilities

### New Capabilities

- `production-pass`: a shipped build whose security, budget and player surface
  have been audited, fixed and guarded.

### Modified Capabilities

None.

## Impact

- Modified: `RealBook-App/server.py`, `RealBook-App/learner.py`,
  `RealBook-App/terms.py`, `RealBook-App/static/index.html`,
  `RealBook-App/test_app.py`, `src-tauri/tauri.conf.json`.
- Added: `openspec/changes/production-pass/**`.
- Dependencies: none.
