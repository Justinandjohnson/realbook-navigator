# Design — pwa-everywhere

## The shell is served by the same server, at the same origin

The front end already calls `/api/...` relative everywhere, so it does not care
which origin it is on. That makes same-origin serving the only option worth
considering: no CORS to open, no second deployment to keep in step, no
cross-origin cookie or permission rules to relearn per browser, and the service
worker's scope can simply be `/`.

A separate static host would split the app into two things that must be released
together — exactly the kind of drift that makes a cached shell talk to a server
that answers differently.

## The cache never touches an API response

`/api/*` is excluded from the service worker entirely: not cached, not served
from cache, not fallback-ed. Everything the app knows about the player comes
from there — the learner, the takes, the chart images, the realtime secret. A
stale answer is worse than a slow one, and a cached secret would be a leak.

Three policies:

- **Navigation** (`/`, `/index.html`): network first, cache only when the network
  fails. So a new release is live on the next load, and the app still opens on a
  train.
- **Static assets** (`/static/*`): cache first, refreshed in the background.
- **Everything else**: untouched, straight to the network.

## The cache name carries the version, so a release cannot leave a stale shell

`/sw.js` is not a static file. The server renders it and stamps the current
`APP_VERSION` into the cache name. A release therefore installs a new worker,
which populates a new cache and deletes every other cache in `activate()`. The
worker calls `skipWaiting()` and the page reloads once on `controllerchange`, so
a player never has to understand why the app looks old.

## Binding and TLS are opt-in, because the default must stay private

`127.0.0.1` remains the default: the library, the books and the microphone
belong to whoever is at the machine. Opening the port hands the whole shelf to
the network, so it happens only when `REALBOOK_HOST` is set.

Off loopback the browser requires a secure context before it will register a
service worker at all — plain `http://192.168.1.20:8900` cannot install a PWA no
matter what the manifest says. So `REALBOOK_TLS_CERT` and `REALBOOK_TLS_KEY`
are read when both are present and uvicorn is given them. Any real certificate
works; a self-signed one is not trusted by iOS without installing a profile,
which is why the documented route is a tunnel that terminates TLS properly.

## Installing is a button where the platform offers one, and one sentence where it doesn't

Chrome and Edge fire `beforeinstallprompt`; the event is held and offered as a
single control. iOS Safari has no such event and no install prompt at all, so
the app states the one action that works there — Share, then Add to Home Screen
— and says nothing once it is already running standalone, because advice for a
thing already done is noise.

## Touch is not a smaller mouse

44 px minimum targets, safe-area padding against the notch and the home
indicator, `overscroll-behavior: none` so a standalone window does not rubber
band, no tap highlight, and no text selection on controls. These are cheap and
they are the difference between "it loads on an iPad" and "it feels like an
app".

## Nothing secret ever reaches the client

The long-lived API key stays on the server; the browser only receives a
short-lived realtime secret, minted per session. Because `/api/*` is never
cached, that secret cannot outlive its session inside the browser's storage.
