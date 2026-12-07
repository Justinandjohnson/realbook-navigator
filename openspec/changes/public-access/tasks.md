# Tasks

## Server

- [ ] `_AUTH_PASS` from `REALBOOK_PASSPHRASE`; `_auth_key(label)` HMAC helper; `_sign`/`_verify`
- [ ] `@app.middleware("http")` with the allow-list, loopback bypass, 401 JSON for `/api/*`
- [ ] `_VISITOR` contextvar; `_visitor_id()` from a verified `rb_vid`, else a fresh one
- [ ] `_owner_vid()` in `BASE/owner.json` (exclusive create, first login wins)
- [ ] `_learner()` -> `LearnerStore` at `BASE` for the owner, `BASE/people/<id>` otherwise; replace the four `LEARNER.` uses
- [ ] `_take_root()` for `_solo_job_path`, `_solo_audio_path`, `_newest_take`; mkdir on demand
- [ ] `GET /api/auth/state`, `POST /api/auth/login`, `POST /api/auth/forget`
- [ ] Cookie helper: `HttpOnly`, `SameSite=Lax`, `Secure` on https, 90 days

## Page

- [ ] Lock overlay: one field, one button, Enter submits, glass styling, no other text input anywhere
- [ ] `/api/auth/state` on boot; show the lock only when the server says locked
- [ ] After a successful login, reload so every pane re-reads with the new cookie

## Proof

- [ ] Suite: passphrase on -> `/api/realtime/session` 401 with no cookie, 200 with one; loopback bypass; wrong passphrase delayed + no cookie; two visitors keep separate learners; forged `rb_vid` gives an empty learner; takes land in the visitor's folder; served shell has no secret
- [ ] Real run: `REALBOOK_PASSPHRASE` set on a scratch port, Playwright loads `/`, sees the lock, types the passphrase, reaches the app, and `/api/solo/result/latest` is 404 for the new visitor
- [ ] Through the tunnel: confirm the public URL asks for the passphrase and the owner's phone keeps their learner
