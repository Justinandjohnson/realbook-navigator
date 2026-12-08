# design

## Decisions

**One record per visitor, beside the identity that already exists.** `allowance.json`
lives in the same folder as that person's learner and keys (`BASE/people/<id>/`), so
there is nothing new to clean up and no database to keep in sync. The owner (loopback)
has no record and is never charged: this machine pays for itself already.

**Micro-dollars, integers, no floats.** `spent_micros` is an integer count of millionths
of a dollar. One dollar is `1_000_000`. Addition of integers cannot drift, and the
comparison against the cap is exact.

**Price from what the turn reported, not from wall-clock time.** A Realtime turn comes
back with `response.usage`: `input_tokens`, `output_tokens`, and the audio/text split in
`input_token_details` / `output_token_details`. Those are the numbers OpenAI bills on, so
they are the numbers used: audio in at $32, audio out at $64, text in at $4, text out at
$16 per million tokens. A minute of silence costs almost nothing; a minute of talking
costs what it really costs.

**A missing or absurd usage figure never invents money.** A turn with no `usage` is
skipped silently. Any single token count above `MAX_TURN_TOKENS = 2_000_000` is clamped
before pricing, so a forged report cannot move the meter by more than a few dollars and
cannot poison the file with a number that breaks arithmetic.

**The stop is a `402`, not a broken session.** `/api/realtime/session` checks the room
before minting an ephemeral credential. At zero it answers `402
{"ok": false, "allowance_exhausted": true, "left_cents": 0}`. The page already wraps
`fetch` for the passphrase card; the same wrapper notices this and shows the key field
with one sentence, so no pane has to know that money exists.

**Their own key ends the meter.** `_key_value("OPENAI_API_KEY")` returning a visitor's
own value means the request is not charged, and `/api/allowance` reports
`"own_key": true` so the UI can say "your key" instead of a number.

## Risks

- The browser reports its own usage. A determined visitor can under-report. Real
  enforcement would need a server-side proxy for Realtime audio, which is a different
  architecture; this is a fairness measure, not a security boundary. Said plainly in
  the proposal rather than implied.
- Prices change. They live in one table (`PRICES`) with a comment naming the page they
  came from, so a change is one edit.
