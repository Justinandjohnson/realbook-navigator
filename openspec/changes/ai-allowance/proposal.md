# ai-allowance

## Why

The public instance is open to anyone (the owner's answer), and every voice turn is
paid for by the owner's OpenAI key. Nothing measures that today, so the first visitor
with a link can spend without limit and nobody can see it happening. A small, visible
allowance per person — about a dollar of coach time — is the fair version: enough to
try the thing properly, then a plain invitation to paste one's own key.

## What changes

- A per-visitor allowance, persisted beside the visitor id, default 100 cents,
  settable with `REALBOOK_ALLOWANCE_CENTS`. The owner on this machine is never metered.
- Pricing from the numbers a Realtime turn actually reports (`response.usage`), using
  OpenAI's published per-million-token rates, stored as integer micro-dollars.
- A hard stop at zero: `/api/realtime/session` answers `402` with
  `{"ok": false, "allowance_exhausted": true}` instead of minting a credential, and the
  settings pane says what happened and offers the key field.
- A visitor who has saved their own key is never metered: their key, their bill.

## Out of scope

- Accounts, sign-in, email, billing, and any way to top up the shared allowance.
- Metering the take judge (`/api/audition/judge`). It is cheap next to a live voice
  session, its audio cost cannot be known before the call, and guessing a price would
  make the number a lie. Named here so it is a known gap, not an oversight.

## Impact

`server.py` (allowance store, `/api/allowance`, `/api/allowance/report`, the gate in
`/api/realtime/session`), `static/index.html` (report usage after each turn, show what
is left, show the stop), `test_app.py` (guards), and the settings pane's wording.
