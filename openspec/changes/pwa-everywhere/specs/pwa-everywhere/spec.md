# Spec Delta

## Purpose

The app has been a macOS bundle, so an iPad or a phone could not use it at all.
This capability makes the same server offer an installable app to every screen
that can reach it — while keeping the port private by default, keeping stale
data out of the player's face, and keeping secrets on the server.

## ADDED Requirements

### Requirement: The shell installs as an app

The system SHALL serve a web app manifest declaring the name, a start URL of
`/`, a scope of `/`, `display: standalone`, a theme colour and a background
colour, together with icons at 192 px and 512 px, a 512 px maskable icon and a
180 px apple-touch icon. The manifest SHALL be served as
`application/manifest+json`.

#### Scenario: A browser sees an installable app
- **WHEN** the manifest is fetched from the running server
- **THEN** it declares `display: standalone` and carries all four icon sizes
- **AND** every icon URL in it answers with a PNG

#### Scenario: Launched from the home screen it is not a browser tab
- **WHEN** the app is opened from an installed icon
- **THEN** the document declares `apple-mobile-web-app-capable` and the window
  runs standalone rather than inside browser chrome

### Requirement: The shell opens without the network, and the API does not

The system SHALL register a service worker whose scope is `/`. The worker SHALL
serve navigation requests network-first with a cached fallback, and SHALL serve
`/static/*` cache-first. The worker SHALL NOT cache, store or serve any request
under `/api/`.

#### Scenario: Reloading with no network still shows the app
- **WHEN** the shell has been loaded once and the network is then unavailable
- **THEN** a navigation request is answered from the cache and the app opens

#### Scenario: A stale answer is never invented
- **WHEN** any `/api/` request is made
- **THEN** it goes to the network and its response is not written to any cache

#### Scenario: A cached secret is impossible
- **WHEN** the realtime session secret is minted
- **THEN** it travels as an `/api/` response and therefore never enters the cache

### Requirement: A release invalidates the previous shell

The worker's cache name SHALL carry the running app version, and `activate`
SHALL delete every cache whose name is not the current one.

#### Scenario: An upgrade leaves nothing stale
- **WHEN** the app version changes and the worker is updated
- **THEN** a new cache is populated, the old cache is deleted, and the page is
  reloaded once by `controllerchange`

#### Scenario: Assets and shell agree after a release
- **WHEN** a player who is offline-updated returns after a release
- **THEN** the shell and its assets both come from the new version

### Requirement: Any reachable device can use it, without opening the port by default

The server SHALL bind `127.0.0.1` unless `REALBOOK_HOST` is set. When both
`REALBOOK_TLS_CERT` and `REALBOOK_TLS_KEY` are present the server SHALL serve
HTTPS. Every front-end request SHALL remain origin-relative.

#### Scenario: The default stays private
- **WHEN** the server starts with no host set
- **THEN** it listens only on loopback

#### Scenario: A device on the network can be given access deliberately
- **WHEN** `REALBOOK_HOST` names an interface
- **THEN** the server listens there and the same origin serves `/` and `/api/`

#### Scenario: A phone can install, which requires HTTPS
- **WHEN** both TLS variables are set
- **THEN** the server answers over HTTPS so a service worker can register

### Requirement: Every surface is usable with a thumb

Interactive controls SHALL present a target of at least 44 px on its shortest
side. The page SHALL respect safe-area insets, SHALL suppress overscroll
rubber-banding, SHALL suppress the tap highlight, and SHALL not select text on
controls.

#### Scenario: A control is thumb-sized
- **WHEN** the dock controls are measured in a phone viewport
- **THEN** each is at least 44 px tall

#### Scenario: A standalone window does not bounce
- **WHEN** the app runs installed on a phone and the top of the page is dragged
- **THEN** the page does not rubber band past its own content

### Requirement: Installing takes one tap where the platform offers it

Where `beforeinstallprompt` is available the app SHALL hold the event and offer
a single control that installs on tap. Where it is not available the app SHALL
state the one action that works on that platform, and SHALL say nothing once the
app is already running installed.

#### Scenario: Chrome offers the install
- **WHEN** the browser fires `beforeinstallprompt`
- **THEN** exactly one install control becomes available and it triggers the
  platform prompt

#### Scenario: iOS is told the one true step
- **WHEN** the app runs in Safari on iOS and is not installed
- **THEN** it names Share, then Add to Home Screen, and offers no other step

#### Scenario: Installed means silence
- **WHEN** the app is running standalone
- **THEN** no install instruction is shown

### Requirement: Nothing secret reaches the client

The client SHALL never be sent the long-lived model API key, and the shell
SHALL contain no key material.

#### Scenario: The key stays on the server
- **WHEN** the served page and the cached shell are searched for key material
- **THEN** none is found, and the only credential the client receives is a
  per-session secret from `/api/realtime/session`
