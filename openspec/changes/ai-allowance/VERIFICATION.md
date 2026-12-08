# ai-allowance — what was measured

Suite guards (all PASS), against a temporary data root so the live instance was never charged:

| Guard | Measured |
|---|---|
| a new visitor starts with about a dollar | `left_cents 100`, `spent_cents 0`, `owner False` |
| a spoken turn is priced from its own tokens | 10 000 audio-in + 20 000 audio-out -> `charged 1 600 000` micro-dollars, `left_cents 0` |
| two browsers are two people | second browser `spent_cents 0` |
| a turn with no usage moves nothing | `charged 0`, `skipped True` |
| an absurd count is clamped | 99 999 999 tokens -> `charged 64 000 000` (2 000 000 ceiling x 32) |
| an empty allowance stops the voice session | `POST /api/realtime/session` -> **402**, `allowance_exhausted True`, message names the key field |
| this machine is its own person | loopback `owner True`, `spent_cents 0` |
| no allowance answer carries a key | no `sk-` token in the body |

Prices used (per 1M tokens, platform.openai.com/docs/pricing, read 2026-12-08): audio in
$32, audio out $64, text in $4, text out $16.

# what was not measured

- **A real two-person session.** The charging was proved with the test client, not with two
  browsers on the public URL spending real money.
- **The browser's report against a real Realtime turn.** The page now posts
  `response.usage` after each turn, but no live session was run to confirm the field names
  arrive exactly as read (`input_token_details.audio_tokens` etc.). If a name differs the
  turn is silently skipped by design, so the failure mode is "not charged", never a
  wrong charge.
- **The take judge is not metered.** Named in the proposal: its audio cost cannot be known
  before the call and guessing a price would make the number a lie.
- **Enforcement.** The browser reports its own usage, so this is a fairness measure rather
  than a security boundary; a determined visitor can under-report.
