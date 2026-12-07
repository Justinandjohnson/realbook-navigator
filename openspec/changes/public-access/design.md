# Design

## One door, and it is off until the owner opens it

`REALBOOK_PASSPHRASE` is read once at import. When it is empty the middleware does
nothing at all, which is what the desktop app and every local test depend on. When it is
set, a request is allowed if **any** of these is true:

- the client address is loopback (`127.0.0.1`, `::1`), so the installed Mac app and the
  LaunchAgent's own health checks are never blocked;
- the path is the shell the lock screen has to load: `/`, `/static/*`, `/sw.js`,
  `/manifest.webmanifest`, `/favicon.ico`;
- the path is under `/api/auth/`;
- the `rb_pass` cookie verifies.

Everything else — every `/api/*` route — answers `401 {"ok": false, "locked": true}`
so the page can show the lock instead of a broken list.

## The cookie is a signature, not a token to steal and guess

The signing key is `hmac` of the passphrase with a fixed label, so changing the
passphrase invalidates every cookie that was issued under the old one, with no
server-side session table.

- `rb_pass` = `hmac("pass").hexdigest()[:32]`.
- `rb_vid` = `<16 hex visitor id>.<hmac("vid:"+id).hexdigest()[:32]>`.

Both are `HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age=90 days`, and `Secure` when the
request arrived over https (the tunnel terminates TLS, so the `x-forwarded-proto` header
is what decides it). A tampered `rb_vid` fails to verify and is replaced by a fresh
random id, so a forged visitor can only ever get an empty one, never somebody's folder.

A wrong passphrase is compared with `hmac.compare_digest` and the response is delayed
400 ms, so the door cannot be brute-forced at speed through one connection.

## Who is the owner

The owner's existing `coach_learner.json` and `solo_takes/` must keep working, on the Mac
and on the owner's phone. So:

1. **Loopback is always the owner.**
2. **The first visitor id that ever logs in is recorded as the owner** in
   `BASE/owner.json`, created with `open(..., "x")` so exactly one id can win a race.
   After that, the owner's phone reads the same learner file it always has, and every
   later visitor gets their own.

## Per-visitor state is a directory, not a column

`LearnerStore` already takes a root directory, so the change is one function:

```
def _learner():            # owner -> BASE, visitor -> BASE/people/<id>
```

The four `LEARNER.` call sites become `_learner().`. The store is created fresh per
request from the root, which is what it already does — it reads and writes a small JSON
file and holds no state of its own.

Takes follow the same shape: `_take_root()` returns `_SOLO` for the owner and
`_SOLO/people/<id>` for everyone else, created on demand. `_solo_job_path`,
`_solo_audio_path` and the newest-take scan all use it, so one player's recordings can
never be listed, fetched, or deleted by another — and `_prune_takes` keeps counting a
bounded folder per person.

## The lock screen is the one place text is allowed

The standing rule is no typing and no dropdowns. A passphrase is the single exception,
because it cannot be chosen from a list and it is not a preference. The overlay is one
labelled field and one button, in the same glass as the rest of the app, and it submits
on Enter. Once the cookie is set the overlay is removed and the page behaves exactly as
it does today.

Nothing else changes: `/api/settings` already reports only whether a key is present and
never its value, and no key material is in the page, so the shell can stay reachable
without the door being open.
