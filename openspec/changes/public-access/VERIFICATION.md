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
