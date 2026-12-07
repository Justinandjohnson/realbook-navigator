# pwa-everywhere

## Why

The app is a macOS bundle. An iPad, a phone, or a Chromebook cannot use it at
all, even though the interface is ordinary web code and the server already
serves it over HTTP.

The reason it never became a web app is that the engine is Python: PyMuPDF
renders the pages, ONNX runs Basic Pitch, the chord listener and the stem
separator, and the books live on the machine running `server.py`. A browser
cannot carry that. What a browser *can* carry is everything the player touches —
the interface, the microphone, the realtime coach — as long as it is pointed at
a server that has the engine.

So the app becomes installable from that server. One URL, on the Mac, the iPad,
the phone, Android and any browser. The macOS bundle stays as the offline copy.

## What changes

- A service worker and a registered shell, so the app installs to the home
  screen or the dock and opens without a network round trip for its own assets.
- The manifest becomes truthful about start URL, scope and icon coverage.
- The server can bind beyond loopback and serve HTTPS, so a device on the same
  network can reach it — both only when asked, because the default must stay
  private to the machine.
- Touch surfaces: 44 px targets, safe areas, no rubber-band scrolling and no
  tap highlight while running standalone.
- One obvious way to install, which is a button where the platform allows one
  and a sentence where it does not (iOS).
- Guards in the suite for all of the above, including that no API response is
  ever cached and no secret reaches the client.

## Impact

- `static/sw.js` — new.
- `static/manifest.webmanifest` — start URL, scope, truthful icons.
- `static/index.html` — registration, install affordance, touch behaviour.
- `server.py` — `/sw.js` with the right headers, manifest content type, bind
  and TLS from the environment, with loopback as the default.
- `test_app.py` — the guards.

Nothing about the teaching, the coach or the audio pipeline changes.
