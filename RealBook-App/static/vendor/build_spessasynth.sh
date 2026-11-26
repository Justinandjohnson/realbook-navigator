#!/bin/sh
# Reproduce the vendored band synthesizer bundle.
#
# The app keeps its no-build promise: static/vendor/spessasynth_core.min.js is a
# single, pre-built ES module committed verbatim. This script is how it was produced,
# so the vendoring is reproducible and auditable. Run it only to upgrade the synth.
#
#   spessasynth_core  4.4.12   Apache-2.0   https://github.com/spessasus/spessasynth_core
#   fflate            0.8.3    MIT         (a dependency, bundled in)
#   stb-vorbis        0.0.8    Apache-2.0  (SF3 support, WASM inlined, bundled in)
#   esbuild           0.28.1   MIT         (the bundler, at build time only)
#
# Output: static/vendor/spessasynth_core.min.js   (a single ESM, ~0.83 MB)
#
# The sound bank is separate and not built by this script; see the vendor README.
set -eu

VENDOR="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cd "$WORK"

npm init -y >/dev/null 2>&1
npm install --no-audit --no-fund spessasynth_core@4.4.12 >/dev/null 2>&1

cat > entry.js <<'EOF'
export {
  BasicMIDI, SoundBankLoader, SpessaSynthProcessor, SpessaSynthSequencer, audioToWav,
} from "spessasynth_core";
EOF

npx --yes esbuild@0.28.1 entry.js --bundle --format=esm --minify --target=es2022 \
  --legal-comments=inline --outfile="$VENDOR/spessasynth_core.min.js"

echo "wrote $VENDOR/spessasynth_core.min.js"
shasum -a 256 "$VENDOR/spessasynth_core.min.js"
