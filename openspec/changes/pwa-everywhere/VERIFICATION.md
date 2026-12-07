# Verification — pwa-everywhere

Everything here is filled in from a measurement on the running app, not from
reading the diff. Anything not measured is named as not measured.

Measured against **v0.12.0**, signed and notarised, on the packaged build at
`http://127.0.0.1:8910` with Playwright Chromium at a 390x844 phone viewport.

## What was measured

### The shell installs as an app

| Claim | How it was checked | Result |
|---|---|---|
| The manifest is served as a manifest | `GET /manifest.webmanifest` | `200`, `content-type: application/manifest+json`, `cache-control: no-cache` |
| Chrome accepts it | `Page.getAppManifest` | `errors: []`, `display: kStandalone`, `scope`/`startUrl`/`id` all `http://127.0.0.1:8910/` |
| All five icons load at the right size | `Page.getAppManifest` + `GET` each `src` | five icons, correct declared sizes, the maskable one flagged; every `src` answers `200` |
| It is genuinely installable | `Page.getInstallabilityErrors` | `installabilityErrors: []` |

### The shell opens without the network, and the API does not

The service worker registers and controls the page on :8910 —
`scope http://127.0.0.1:8910/`, `controller: true`,
`src http://127.0.0.1:8910/sw.js`.

`caches.keys()` is **`['rb-shell-0.12.0']`** with exactly six entries: `/`,
`/static/index.html`, `/manifest.webmanifest`, `/static/branding/favicon.svg`,
`icon-192.png`, `icon-512.png`. Logos, page images and the book PDFs are not
precached, so a first install stays small.

With `context.setOffline(true)` and a reload the whole shell rendered — title
`RealBook Navigator`, the dock present with its label `Start listening`,
425 356 bytes of DOM, `navigator.onLine === false`. A `/api/map` call in that
state **threw `TypeError: Failed to fetch`** rather than answering from a cache,
before and after the offline period (`api cached []` both times); the only page
error logged was that deliberate offline call. Back online the page stayed
intact.

### A release invalidates the previous shell

Observed live, on a throwaway origin (`:8940`) that serves the real `sw.js` with
the version stamp rewritten, so two versions can be crossed without shipping:

1. First load cached **`rb-shell-proxyA`** (six entries), controlled.
2. The stamp changed to `proxyB` and `registration.update()` ran. While the new
   worker installed, both `rb-shell-proxyA` and `rb-shell-proxyB` existed.
3. After activation **only `rb-shell-proxyB` (six entries) remained** and the new
   worker was the controller. No page errors.

That is the requirement: `skipWaiting` moves the new worker in, `activate`
deletes every other cache, and `controllerchange` reloads the page exactly once.

### Reachable without opening the port by default

`server.py` binds `REALBOOK_HOST`, defaulting to `127.0.0.1`; TLS is passed to
uvicorn only when both `REALBOOK_TLS_CERT` and `REALBOOK_TLS_KEY` are set. The
front end makes relative `/api` calls only, so no origin is baked in. Guarded in
`test_app.py`; **not** exercised over a real TLS origin.

### Thumb-sized surfaces

`overscroll-behavior: none` on `html,body`, `-webkit-tap-highlight-color:
transparent`, and a `@media (pointer: coarse)` block giving `.vtalk`, `.vbrief`,
`.chip`, `.tab`, `.cta`, `.lchip`, `.hit` and `.seg button` a 44 px minimum
height. The page loads with no page errors at 390x844. Guarded in `test_app.py`;
the 44 px height itself was **not** measured per element on a real touchscreen.

### One tap to install

The dock carries `#vinstall`, hidden until `beforeinstallprompt` fires; clicking
it calls `prompt()`, and on iOS the button reads `Add to Home Screen` and writes
`Tap Share, then Add to Home Screen.` into `#vnote`. Hidden when already
standalone. Guarded in `test_app.py`.

### Nothing secret reaches the client

The served `/` HTML matches no `sk-[A-Za-z0-9_-]{20,}` token; only the
per-session realtime secret is minted client-side and it expires. Guarded in
`test_app.py`.

## What was not measured

- **A real iPhone, iPad or Android device.** Everything above is Chromium on the
  same Mac. iOS installs through Share → Add to Home Screen and has no
  `beforeinstallprompt`; that path is implemented but unproven by measurement.
- **The install prompt click itself.** Headless Chromium never fires
  `beforeinstallprompt`, so `prompt()` was never executed. Installability is
  proven through Chrome's own `getInstallabilityErrors`, not by installing.
- **A real HTTPS origin.** Service workers need a secure context, so a phone
  cannot install from `http://192.168.x.x`. The TLS wiring exists and is guarded,
  but no certificate was presented and nothing was loaded over TLS.
- **A genuine release bump on the real origin.** The upgrade was proven by
  re-stamping the same worker on a side origin, not by shipping 0.12.1 to
  :8910. The mechanism is identical (the server stamps `__V__` from
  `APP_VERSION`), but the real transition is unobserved.
- **Behaviour with the books absent.** The shell is cached, but a page or chart
  that is not cached needs the server; offline those simply fail, which is the
  intended design and was observed only as the API fetch error above.
