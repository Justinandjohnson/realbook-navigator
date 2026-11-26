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

## The band synthesizer and its sound bank

The band is rendered to a WAV **offline in the browser**, not by a second transport. The
synth is vendored here and loaded lazily (its own module import, only when the band is
first used), so the app stays a no-build vanilla SPA.

| File | Package / source | Version | Size | Licence | Method |
|---|---|---|---|---|---|
| `spessasynth_core.min.js` | `spessasynth_core` | 4.4.12 | 833,189 B | Apache-2.0 (© 2026 Spessasus) | bundled with esbuild 0.28.1 |
| `GeneralUserGS.sf3` | GeneralUser GS (S. Christian Collins), as bundled with SpessaSynth | 2.0.x SF3 | 8,423,728 B | GeneralUser GS License v2.0 (permissive) | downloaded verbatim |

- **`spessasynth_core` (Apache-2.0)** is the SF2/SF3/DLS/MIDI engine. It does offline
  synthesis in pure TypeScript with no Web Audio requirement — `SpessaSynthProcessor`
  renders to buffers and `audioToWav` writes the WAV — which is why the browser can render
  a track on the main thread with no `AudioWorklet`. Its only dependencies, `fflate`
  (MIT) and `stb-vorbis` (Apache-2.0, WASM inlined), are folded into the bundle by
  `build_spessasynth.sh`, so there is no bare import and no sibling asset to vendor.
- **`GeneralUserGS.sf3`** is a General MIDI sound bank, 8.0 MB compressed (Ogg Vorbis).
  It is the bank SpessaSynth itself ships and is verified an *excellent* match for it. Its
  licence (in `GeneralUserGS.LICENSE.txt`) is the permissive **GeneralUser GS License v2.0**,
  which permits use and redistribution. The licence text is honest that the author cannot
  be 100% certain of every contained sample's origin — recorded here, not hidden.

**Checksums (pinned):**

```
spessasynth_core.min.js  bb1b91947997f85d78400152064829d485ef60315d2e5949226e35fc38fd688
GeneralUserGS.sf3        e2ed326ff44d15f78f2fdc72403b6fa6b77ee7266d3aad0d2198bc95797bc66c
```

`build_spessasynth.sh` in this folder reproduces the bundle. No iReal Pro SoundFont
("iReal Sounds"), style pack, Real Drums audio, font or branding is vendored here.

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
