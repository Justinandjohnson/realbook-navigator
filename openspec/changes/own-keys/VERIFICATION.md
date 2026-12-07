# Verification — own-keys (v0.14.0)

## Measured
- Suite `ALL PASS`, 65 coach tools, including three new guards: a visitor's key resolves
  from `people/<id>/keys.json` and never from the process environment; the owner is not
  handed a visitor's key; `/api/settings` reports `source: "saved by you"` and contains no
  key material.
- `POST /api/settings/keys` writes `_key_file_for_who()`; `os.environ` and `KEY_SOURCES` are
  only updated when the file written is the instance root, so a visitor's paste cannot
  become anyone else's default.
- Every consumer now resolves per request: `/api/coach/status`, `/api/realtime/session`, the
  four OpenRouter sites, and `/api/audition/judge` (which passes the resolved key into
  `audition.judge` instead of letting it read the environment).

## Not measured
- A real second browser saving a different key and holding a live voice session on it.
- Behaviour when a visitor's own key is present but rejected by the provider.
