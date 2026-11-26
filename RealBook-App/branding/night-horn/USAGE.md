# Night Horn — RealBook Navigator

The mark: **the horn reduced to a bold hook, a flared bell and a dark void.**
A J-shaped bore with two mouthpiece dots, opening into a flared bell whose lip
is cut out of the shape rather than drawn on it. One idea, one colour, readable
at 16 px.

- Chosen direction: **B · Night Horn** (from the round-2 concept sheet).
- Master: `night-horn.svg` — `viewBox="0 0 256 256"`, one colour `#000000`.
- Audited 99/100 (1 colour, no gradients, no live text, no rasters).

## Files

| File | What it is |
|---|---|
| `night-horn.svg` | the master symbol, one colour black, 256×256 |
| `night-horn.png` | PNG of the master (transparent) |
| `night-horn-horizontal.svg` | mark + wordmark on one baseline, 1273×256 |
| `night-horn-stacked.svg` | mark above a smaller wordmark, 408×362 |
| `kit/night-horn-black.svg` | the symbol as shipped black ink |
| `kit/night-horn-white.svg` | the symbol reversed, for dark backgrounds |
| `kit/night-horn-mono-f0b866.svg` | the symbol in brand amber `#f0b866` |
| `kit/night-horn-mono-d99b45.svg` | the symbol in deep amber `#d99b45` |
| `kit/night-horn-square.svg` | square (non-rounded) cut, for platforms that mask it themselves |
| `kit/night-horn-favicon.svg` | simplified cut for 16–32 px |
| `kit/night-horn-app-icon.svg` | symbol on the rounded `#08090d` tile — **the app icon** |
| `kit/night-horn-horizontal[-white].svg` | lockups, black and reversed |
| `kit/night-horn-<variant>-<n>.png` | every variant rendered at 512/180/64/32/16 |
| `kit/favicon.ico`, `favicon-16/32/48.png` | browser favicons |
| `kit/apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `maskable-512.png` | home-screen / PWA icons |
| `kit/site.webmanifest`, `kit/head-snippet.html` | the web-icon manifest and the `<head>` block |
| `make_lockups.py` | rebuilds the two lockups from the master |

## Colour

| Role | Value |
|---|---|
| Ink (default) | `#000000` |
| Reversed | `#FFFFFF` on `#08090d` |
| Brand amber | `#f0b866` |
| Brand deep amber | `#d99b45` |
| Tile background | `#08090d` |

The mark is one colour. Amber is for small accents and the app tile; the
black and reversed cuts are the defaults.

## Clear space and minimum sizes

- **Clear space:** leave at least **¼ of the mark's height** free on all sides.
  Nothing enters that band — no text, no rule, no other logo.
- **Minimum sizes:** symbol **16 px**; app icon **32 px**; favicon **16 px**
  (use the `favicon` cut below 32 px); horizontal lockup **120 px wide**;
  stacked lockup **64 px wide**.
- Below those, switch to the simplified cuts rather than scaling the master down.

## Approved backgrounds

| Background | Use |
|---|---|
| White / near-white | black ink |
| `#08090d` (app background) | white ink, or amber |
| Amber `#f0b866` / `#d99b45` | black ink |
| Photographs | white ink over a darkened area, or place the mark on the tile |

## Don't

- Don't stretch, squeeze, rotate or re-draw the proportions.
- Don't add shadows, glows, gradients, bevels or outlines.
- Don't re-colour it outside the palette above.
- Don't put black ink on a mid-tone or a busy photograph.
- Don't rebuild the wordmark in a different typeface, and don't letterspace it.
- Don't use the mark as a bullet, a pattern tile or a texture.

## Where it is wired in the app

| Slot | Path |
|---|---|
| App header (`.mark`) | `/static/branding/logo-64.png` |
| Apple touch icon | `/static/branding/apple-touch-icon.png` |
| Favicon | `/static/branding/favicon.svg`, `favicon.ico` |
| PWA icons | `/static/branding/icon-192.png`, `icon-512.png`, `maskable-512.png` |
| Web manifest | `/static/manifest.webmanifest` |
| Desktop app icon | `src-tauri/icons/` — regenerate with `tauri icon branding/night-horn/night-horn-app-icon.png` |

Served copies live in `/Users/jjohnson/Jazz/RealBook-App/static/branding/` and are
plain resizes of the kit renders; re-run the kit export and copy them across if
the master ever changes.

## Licensing — read before print or trademark use

- **The mark is original**, drawn for this project. No clearance search has
  been run; a trademark attorney should clear it before any commercial launch.
- **The wordmark is outlined from SF Pro Rounded**, the face the app's interface
  already uses. Apple licenses SF Pro for **Apple-platform UI use**, not for
  redistribution as artwork. Outlined in the app and on-screen: fine. For print,
  merchandise, a trademark filing or any third-party use, **redraw the lettering
  or license a logo face** (the letterforms are real paths, so a designer can
  trace them, but the licence has to change with the use).
- Everything in `kit/` that is generated artwork is ours to ship.
