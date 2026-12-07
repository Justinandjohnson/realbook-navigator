# Public access: anyone can use it, and nobody can break anyone else

## Why

`https://realbook.lyokoandco.com` already serves the whole app through a Cloudflare
tunnel, and the person who owns it wants other people to be able to use it — with the
book library that is already on this Mac, not a bring-your-own-PDF version. The library
is copyrighted and personal: this is a shared personal instance, not a product.

Today the server is a single-user program that happens to have a public address:

- **Nothing stands in front of it.** Anyone with the URL can spend the owner's OpenAI
  credit a minute at a time, and can render PDF pages out of the books.
- **All progress is one file.** `LEARNER = LearnerStore(BASE)` reads and writes one
  `coach_learner.json`, so a second player's horn and checkpoint overwrite the first
  player's.
- **All takes are one folder.** `solo_takes/` is shared, and `/api/solo/result/latest`
  answers with whichever take was saved last, by anyone.

So "anyone can use it" cannot be a DNS change. It needs a door and it needs per-visitor
state.

## What changes

1. **A shared passphrase, off unless the owner sets one.** `REALBOOK_PASSPHRASE` turns
   the gate on; unset keeps today's behaviour, so the desktop app and localhost are
   untouched. A correct passphrase sets a signed cookie for ninety days. Loopback
   clients are always allowed through, so the installed Mac app never sees a lock.
2. **Each visitor gets their own learner and their own takes**, keyed by a random
   visitor id in a signed cookie. The owner (loopback, or the first passphrase holder)
   keeps the existing `coach_learner.json` and `solo_takes/` exactly where they are.
3. **A lock screen that is one field and one button** — the only text input in the app,
   because a passphrase cannot be picked from a list. Everything else stays chips.
4. **The server never puts the passphrase or a key in the page.** The cookie is
   `HttpOnly`, the signature is `HMAC-SHA256` over the value, and a failed attempt is
   delayed so the door cannot be hammered.

## Impact

- `server.py`: one auth middleware, `/api/auth/{state,login,forget}`, a visitor
  contextvar, `_learner()` replacing the single `LEARNER`, `_take_root()` for the take
  paths and the newest-take scan.
- `static/index.html`: the lock overlay, shown only when the server says it is locked.
- `learner.py`: unchanged — it already takes a root directory.
- Not in scope: accounts, passwords, email, billing. The books stay where they are and
  stay unpublished; this is a personal instance shared with people the owner knows.
