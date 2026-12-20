#!/usr/bin/env bash
# Build the iOS or Android app.
#
# Why this script exists: the desktop build uses Homebrew's rustc (1.87), which
# ships only the host standard library. The iOS and Android standard libraries
# live in the rustup toolchain (1.96.1), so a mobile build has to run with
# rustup's cargo first on PATH. This script does exactly that and leaves the
# desktop toolchain untouched.
#
# Usage:
#   scripts/build-mobile.sh ios            # device build, signed
#   scripts/build-mobile.sh ios-sim        # simulator build
#   scripts/build-mobile.sh android        # APK + AAB
set -euo pipefail

export PATH="$HOME/.cargo/bin:$PATH"

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$APP_DIR"

echo "rustc: $(rustc --version)"
echo "cargo: $(cargo --version)"

case "${1:-ios-sim}" in
  ios)
    rustup target add aarch64-apple-ios
    npm run -- tauri ios build --target aarch64
    ;;
  ios-sim)
    rustup target add aarch64-apple-ios-sim
    npm run -- tauri ios build --debug --target aarch64-sim
    ;;
  android)
    rustup target add aarch64-linux-android armv7-linux-androideabi i686-linux-android x86_64-linux-android
    npm run -- tauri android build
    ;;
  *)
    echo "usage: $0 [ios|ios-sim|android]" >&2
    exit 2
    ;;
esac
