# Vendored libraries

Everything in this folder is a third-party library committed verbatim so the app keeps its
**no-build-step** promise: no bundler, no npm at runtime, nothing fetched from a CDN. Each file below
was downloaded from the published package and its version, size and licence verified against that
package (not from memory).

| File | Package | Version | Size | Licence | Source URL |
|---|---|---|---|---|---|
| `opensheetmusicdisplay.min.js` | `opensheetmusicdisplay` | 3.0.0 | 1,495,913 B | BSD-3-Clause (© 2019 PhonicScore) | `https://cdn.jsdelivr.net/npm/opensheetmusicdisplay@3.0.0/build/opensheetmusicdisplay.min.js` |
| `pitchy.js` | `pitchy` | 4.1.0 | 18,393 B | MIT (© 2018–2021 Ian Johnson) | `https://cdn.jsdelivr.net/npm/pitchy@4.1.0/index.js` |
| `fft.js` | `fft.js` | 4.0.4 | 13,124 B | MIT (© Fedor Indutny) | `https://cdn.jsdelivr.net/npm/fft.js@4.0.4/lib/fft.js` |
| `idb.js` | `idb` | 8.0.4 | 3,672 B | ISC (© 2016 Jake Archibald) | `https://cdn.jsdelivr.net/npm/idb@8.0.4/build/umd.js` |

All four were the latest published version of their package when vendored (checked against the npm
registry: `opensheetmusicdisplay` latest 3.0.0, `pitchy` latest 4.1.0, `idb` latest 8.0.4).

## What each one is for

- **OpenSheetMusicDisplay** renders MusicXML to SVG and transposes it. It is the single engine for
  both the chord sheet and the transposed chord sheet. Its `IntervalTransposeCalculator` re-spells
  key signatures, notes and chord symbols with interval-correct enharmonics, which is the reason it
  was chosen over transposing by semitone count. The published `.min.js` is a self-contained UMD
  build — VexFlow and the font handling are inside it, so there is no sibling asset to vendor.
- **pitchy** is the microphone tuner's pitch detector (McLeod Pitch Method), with **fft.js** as its
  only dependency.
- **idb** is the thin, promise-based wrapper over IndexedDB used for local app state (practice log,
  annotations, bar maps). Its UMD build is used so it needs no module system.

## Local modifications (both are required, both are deliberate)

These are the only edits to vendor code, and they exist solely because there is no bundler to do
them:

1. `fft.js` — the published `lib/fft.js` is a CommonJS module ending in `module.exports = FFT;`,
   which cannot run in a browser. That single line was changed to `export default FFT;`.
2. `pitchy.js` — its first line is `import FFT from "fft.js";`, a bare specifier that only a bundler
   can resolve. It was changed to `import FFT from "./fft.js";`.

Both files were syntax-checked as ES modules after the edit, and `opensheetmusicdisplay.min.js` and
`idb.js` were loaded to confirm they export `OpenSheetMusicDisplay` / `IntervalTransposeCalculator`
and `openDB` respectively.

To update a library: download the new file, re-apply the two edits above if it is `fft.js` or
`pitchy.js`, then update this table with the new version and size.
