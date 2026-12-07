# public-access

## ADDED Requirements

### Requirement: A shared instance has a door

When `REALBOOK_PASSPHRASE` is set, every `/api/*` route except `/api/auth/*` SHALL require
a valid session, and the page SHALL say so instead of failing silently. When it is unset the
server behaves exactly as it does today, so the desktop app and local tests are
unaffected.

#### Scenario: A stranger with the URL cannot spend the owner's credit

- **WHEN** a request reaches `/api/realtime/session` from a public address with no session
- **THEN** the answer is `401` with `{"ok": false, "locked": true}`
- **AND** no OpenAI client secret is minted

#### Scenario: The right passphrase opens the door for ninety days

- **WHEN** `POST /api/auth/login` carries the configured passphrase
- **THEN** the answer is `200` and it sets `rb_pass` and `rb_vid`
- **AND** both cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` when the request came over https
- **AND** the following `/api/*` request with that cookie succeeds

#### Scenario: A wrong passphrase fails slowly and does not set a cookie

- **WHEN** `POST /api/auth/login` carries a wrong passphrase
- **THEN** the answer is `401` after a deliberate delay of at least 400 ms
- **AND** no `rb_pass` cookie is set

#### Scenario: Local use is never locked out

- **WHEN** a request arrives from `127.0.0.1` or `::1` while a passphrase is configured
- **THEN** it is allowed without any cookie
- **AND** the installed Mac app keeps working unchanged

#### Scenario: The shell still loads so the lock can be shown

- **WHEN** a locked visitor requests `/`, `/static/index.html`, `/sw.js`, or `/manifest.webmanifest`
- **THEN** each is served normally
- **AND** the page renders one passphrase field and one button

### Requirement: One player's progress is not another player's

Learner state SHALL be keyed to the visitor. The owner SHALL keep the file that already exists.

#### Scenario: Two visitors keep separate learners

- **WHEN** two different signed visitor ids each read and then update the learner
- **THEN** each reads back the instrument and checkpoint it wrote
- **AND** neither sees the other's

#### Scenario: The owner keeps what they already had

- **WHEN** the first visitor id ever to log in is recorded in `BASE/owner.json`
- **THEN** that visitor's learner is `BASE/coach_learner.json`, the file that existed before this change
- **AND** a later visitor's learner is `BASE/people/<their id>/coach_learner.json`

#### Scenario: A forged visitor cookie cannot impersonate anyone

- **WHEN** `rb_vid` is edited so its signature no longer matches
- **THEN** the value is ignored and a fresh random id is issued
- **AND** the request reads an empty learner rather than another person's

### Requirement: One player's recordings are not another player's

Takes SHALL be stored per visitor, and the "latest take" question SHALL be answered only
from the asker's own folder.

#### Scenario: A take is written inside the visitor's own folder

- **WHEN** a take is saved by a non-owner visitor
- **THEN** its record and audio live under `solo_takes/people/<their id>/`
- **AND** the owner's `solo_takes/` is untouched

#### Scenario: Latest means latest for the asker

- **WHEN** `/api/solo/result/latest` is asked by a visitor who has saved nothing
- **THEN** the answer is `404` even if other visitors have takes on disk

### Requirement: The door does not leak what it protects

The door SHALL reveal nothing that helps someone through it, and the shell that a locked
visitor can read SHALL carry no secret.

#### Scenario: No secret is in the served shell

- **WHEN** the page shell is served to a locked visitor
- **THEN** it contains no passphrase, no API key, and no long token
- **AND** the only way in is the login route

#### Scenario: Changing the passphrase closes every open door

- **WHEN** `REALBOOK_PASSPHRASE` changes and the server restarts
- **THEN** cookies signed under the old passphrase no longer verify
- **AND** those visitors see the lock again
