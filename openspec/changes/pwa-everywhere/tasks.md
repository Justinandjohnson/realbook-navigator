# Tasks — pwa-everywhere

## Shell
- [ ] `static/sw.js`: versioned cache, network-first navigation, cache-first
      `/static/*`, hard skip of `/api/*`, activate deletes stale caches,
      `skipWaiting`, `controllerchange` reload once.
- [ ] `server.py`: `/sw.js` route that stamps `APP_VERSION` into the cache name,
      served as `text/javascript` with `Service-Worker-Allowed: /` and `no-cache`.
- [ ] `server.py`: manifest served as `application/manifest+json`.
- [ ] `static/manifest.webmanifest`: `scope: "/"`, truthful icons, `id`.
- [ ] `static/index.html`: register the worker on load, only when the page is
      not a file:// document.

## Reach
- [ ] `server.py`: `REALBOOK_HOST` for the bind (loopback default), and TLS when
      both `REALBOOK_TLS_CERT` and `REALBOOK_TLS_KEY` are set.
- [ ] `free_port()` keeps working for both binds.

## Touch
- [ ] 44 px minimum on dock controls and the segmented tabs.
- [ ] `overscroll-behavior`, tap highlight, control selection, safe-area insets.

## Install
- [ ] Hold `beforeinstallprompt`, expose one control, call `prompt()` on tap.
- [ ] iOS Safari: name Share → Add to Home Screen, hide when `standalone()`.
- [ ] Hide the whole affordance when installed.

## Proof
- [ ] Suite guards for: manifest fields and content type, service worker headers,
      `/api/*` never cached, versioned cache name, loopback default, TLS env path,
      44 px targets, install affordance, no key material in the shell.
- [ ] Real browser run: install, reload offline, upgrade across a version bump.
- [ ] `openspec validate pwa-everywhere --strict`.
- [ ] Release 0.12.0 through `release.sh` (signed, notarized, installed).
