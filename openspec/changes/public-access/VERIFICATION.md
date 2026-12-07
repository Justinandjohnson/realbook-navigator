# Verification — public-access (v0.13.0)

## What was measured

- **The suite.** `test_app.py` prints `ALL PASS` with 65 coach tools, including seven door
  guards: a stranger sees `{"locked": true, "local": false}` from `/api/auth/state`; every
  `/api/*` answers `401 {"ok": false, "locked": true}` without the passphrase; a wrong
  passphrase is refused after ~400 ms and sets no cookie; the right one sets `rb_pass` and
  `rb_vid`; the same client then reads `/api/map`; a loopback client is never locked out;
  and the page contains the passphrase card and stores nothing after it.
- **`openspec validate public-access --strict`** → `Change 'public-access' is valid`.
- **The release.** Signed with `Developer ID Application: Justin Johnson (5B3C6B525H)`,
  hardened runtime, notarised, stapled. `spctl -a -vvv -t exec` on the installed app →
  `accepted`, `source=Notarized Developer ID`, on both the bundle and `/Applications`.
- **Both servers.** `:8900` and `:8910` report `0.13.0`; `/api/auth/state` on loopback is
  `{"ok":true,"locked":false,"open":true,"local":true,"owner":true}`; the public URL serves
  0.13.0.

## What was not measured

- **The door has not been switched on.** `REALBOOK_PASSPHRASE` is not in the LaunchAgent, so
  the public instance is still open by the owner's choice. Until it is set, the guards above
  are the only evidence the gate works.
- **A second real browser** claiming its own `people/<id>` folder, and the owner/visitor split
  on live machines, were not exercised end to end.
- **The disk image's `spctl -t open`** reports `rejected / Insufficient Context` even though
  the DMG is signed, notarised and stapled (`stapler validate` passes, `codesign --verify`
  is `valid on disk`). The application inside it assesses as `Notarized Developer ID`, which
  is what Gatekeeper checks when the app is launched. The DMG assessment itself is unproven
  on a machine that did not build it.
- **The 232 MB DMG upload needed three attempts** — two ended in
  `HTTPClientError.deadlineExceeded` and the third was accepted. That is a network timeout on
  this connection, not a build fault, but `release.sh` stops rather than retrying, so a slow
  link can abort a release after a good build.

## The owner kept it open (v0.13.1)

Asked whether to lock the public URL, the owner chose **"Leave it open to anyone"**. So
`REALBOOK_PASSPHRASE` is not set and the door never engages; the per-player isolation still
had to work, which it did not in 0.13.0 (with no passphrase there was no key to sign a
visitor id, so every visitor was the owner). The signing key is now a local secret —
`REALBOOK_SECRET`, or `visitor.key` written once at 0600 — and the middleware signs a visitor
id for every non-loopback request, door or no door.

Measured through the public URL after 0.13.1:

- two plain `GET /api/map` requests each returned a **different** `rb_vid`
  (`219d7653…` and `ef4d0c71…`), so two browsers are two people;
- the same request on loopback set **no** visitor cookie, so this machine stays the owner;
- a forged id (`deadbeefdeadbeef.0000`) is replaced rather than trusted (suite guard);
- both servers report 0.13.1, and the public URL reports 0.13.1.
