#!/bin/bash
# The one local release method for RealBook Navigator.
#
# There is no hosted pipeline: the two GitHub Actions workflows were removed
# because the account's runner minutes are refused ("recent account payments
# have failed or your spending limit needs to be increased"), so no job ever
# started. Everything a release needs is already here on this machine, and this
# script is the whole recipe.
#
# It gates first, builds second, checks third, installs fourth, and then PRINTS
# the commands that publish. It never pushes and never tags: publishing stays a
# deliberate act by the owner.
#
#   gates   1. the test suite prints ALL PASS
#           2. every OpenSpec change passes `openspec validate --strict`
#   builds  3. the sidecar, but only when this platform's binary is missing
#           4. the application and the disk image
#   checks  5. the built bundle carries no live key and no token
#   install 6. the application is copied into /Applications
#
# Needs the same three environment values the test suite needs, read from the
# launch agent that already holds them. Nothing is written down.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(cd "$SCRIPT_DIR/../.." && pwd)"          # RealBook-App
REPO="$(cd "$APP/.." && pwd)"                   # the repository root
PY="/opt/homebrew/bin/python3"
PLIST="$HOME/Library/LaunchAgents/com.jjohnson.realbook.plist"

step()  { printf '\n== %s\n' "$*"; }
die()   { printf '\nrelease stopped: %s\n' "$*" >&2; exit 1; }

[ -x "$PY" ] || die "no python at $PY"

# ---- gate 1: the test suite ------------------------------------------------
# test_app.py imports the server in-process, so it needs the data root and the
# keys. They are read from the launch agent, never printed, never copied.
step "gate 1/2  the test suite"
[ -f "$PLIST" ] || die "no launch agent at $PLIST, so the key environment cannot be read"
REALBOOK_HOME="$(/usr/libexec/PlistBuddy -c 'Print :EnvironmentVariables:REALBOOK_HOME' "$PLIST" 2>/dev/null || true)"
OPENAI_API_KEY="$(/usr/libexec/PlistBuddy -c 'Print :EnvironmentVariables:OPENAI_API_KEY' "$PLIST" 2>/dev/null || true)"
OPENROUTER_API_KEY="$(/usr/libexec/PlistBuddy -c 'Print :EnvironmentVariables:OPENROUTER_API_KEY' "$PLIST" 2>/dev/null || true)"
[ -n "$REALBOOK_HOME" ] || die "the launch agent does not carry REALBOOK_HOME"
[ -n "$OPENAI_API_KEY" ] || die "the launch agent does not carry OPENAI_API_KEY"
[ -n "$OPENROUTER_API_KEY" ] || die "the launch agent does not carry OPENROUTER_API_KEY"
export REALBOOK_HOME OPENAI_API_KEY OPENROUTER_API_KEY

TESTS="$(cd "$APP" && "$PY" test_app.py 2>&1)" || die "the test suite did not finish cleanly"
printf '%s\n' "$TESTS" | tail -n 3
printf '%s\n' "$TESTS" | grep -q '^ALL PASS$' || die "the test suite did not print ALL PASS"

# ---- gate 2: every change validates ----------------------------------------
step "gate 2/2  every OpenSpec change validates"
[ -d "$REPO/openspec/changes" ] || die "no openspec/changes directory at $REPO"
for dir in "$REPO"/openspec/changes/*/; do
  name="$(basename "$dir")"
  [ "$name" = "archive" ] && continue
  if ! ( cd "$REPO" && openspec validate "$name" --strict ) >/dev/null 2>&1; then
    die "openspec validate $name --strict failed"
  fi
  printf '   ok  %s\n' "$name"
done

# ---- build -----------------------------------------------------------------
VERSION="$("$PY" - "$APP/src-tauri/tauri.conf.json" <<'PY'
import json, sys
print(json.load(open(sys.argv[1]))["version"])
PY
)"
TRIPLE="$(rustc --print host-tuple)"
SIDECAR="$APP/src-tauri/binaries/realbook-server-$TRIPLE"
LIB="${REALBOOK_LIBRARY_SRC:-$REPO/Library}"

# The sidecar freezes the server, the static directory and the packages, so it may
# be reused only while it is newer than every one of them. A stale sidecar would
# ship the previous release's code inside this one — which is exactly what happened
# once: a release reused a sidecar built before a route and a static file changed.
step "build  sidecar ($TRIPLE)"
SIDECAR_INPUTS=()
for p in "$APP/server.py" "$APP/static" "$APP/coach" "$APP/drills" "$APP/solo" "$APP/band" \
         "$APP/songbook" "$APP/chartexport" "$APP/isolate" "$APP/listen" \
         "$APP/drills.py" "$APP/remote.py" "$APP/importer.py" \
         "$APP/learner.py" "$APP/tools" \
         "$LIB/fingerings" \
         "$APP/requirements.txt" "$APP/src-tauri/scripts/build-sidecar.sh" \
         "$APP/src-tauri/scripts/fetch-models.sh"; do
  [ -e "$p" ] && SIDECAR_INPUTS+=("$p")
done
SIDECAR_STALE=""
if [ ! -x "$SIDECAR" ]; then
  SIDECAR_STALE="it is not built yet"
elif [ -n "$(find "${SIDECAR_INPUTS[@]}" -newer "$SIDECAR" -print -quit 2>/dev/null)" ]; then
  SIDECAR_STALE="a source it freezes is newer than it"
fi
if [ -z "$SIDECAR_STALE" ]; then
  printf '   present and current, reused: %s\n' "$(du -h "$SIDECAR" | cut -f1)"
else
  printf '   rebuilding: %s\n' "$SIDECAR_STALE"
  "$APP/src-tauri/scripts/build-sidecar.sh"
fi

step "build  application and disk image (version $VERSION)"
"$APP/src-tauri/scripts/build-app.sh"

BUNDLE="$APP/src-tauri/target/release/bundle"
APP_BUNDLE="$BUNDLE/macos/RealBook Navigator.app"
DMG="$BUNDLE/dmg/RealBook Navigator_${VERSION}_aarch64.dmg"
[ -d "$APP_BUNDLE" ] || die "no application bundle at $APP_BUNDLE"
[ -f "$DMG" ] || die "no disk image at $DMG"

# ---- check -----------------------------------------------------------------
step "check  the built bundle carries no secret"
"$APP/src-tauri/scripts/scan-for-secrets.sh" "$APP_BUNDLE" "$APP_BUNDLE/Contents/MacOS/realbook-server" "$BUNDLE" \
  || die "the secrets scan found a live key or a token in the built bundle"

# ---- sign, notarize, staple ------------------------------------------------
# An ad-hoc bundle is refused by Gatekeeper on every Mac but this one, and it is
# ad-hoc because there is no Developer ID certificate until one is asked for.
# Xcode -> Settings -> Accounts -> the team -> Manage Certificates... -> + ->
# Developer ID Application. Four clicks, and it lands in the login keychain.
step "sign   Developer ID Application, hardened runtime"

NOTARY_PROFILE="${NOTARY_PROFILE:-rb-notary}"
# The keychain profile can disappear (a restored keychain, a new login), and then
# every notarize fails with "No Keychain password item found". An App Store
# Connect key path works without any stored credential, so it wins when it is set.
NOTARY_KEY="${REALBOOK_NOTARY_KEY:-}"
NOTARY_KEY_ID="${REALBOOK_NOTARY_KEY_ID:-}"
NOTARY_ISSUER="${REALBOOK_NOTARY_ISSUER:-}"
SIGN_ID="$(security find-identity -v -p codesigning \
  | sed -n 's/.*"\(Developer ID Application: [^"]*\)"$/\1/p' | head -1)"
if [ -z "$SIGN_ID" ]; then
  die "no Developer ID Application identity in the keychain.
   Xcode -> Settings -> Accounts -> the Justin Johnson team (5B3C6B525H)
   -> Manage Certificates... -> + -> Developer ID Application, then run this again."
fi
printf '   identity: %s\n' "$SIGN_ID"

ENT_APP="$APP/src-tauri/entitlements.app.plist"
ENT_SIDE="$APP/src-tauri/entitlements.sidecar.plist"
[ -f "$ENT_APP" ] || die "no entitlements at $ENT_APP"
[ -f "$ENT_SIDE" ] || die "no entitlements at $ENT_SIDE"

# inside out: the sidecar is signed first, or the app's signature covers a binary
# whose own signature is still the linker's.
codesign --force --options runtime --timestamp \
  --identifier com.jjohnson.realbook.server --entitlements "$ENT_SIDE" \
  --sign "$SIGN_ID" "$APP_BUNDLE/Contents/MacOS/realbook-server"
codesign --force --options runtime --timestamp \
  --identifier com.jjohnson.realbook --entitlements "$ENT_APP" \
  --sign "$SIGN_ID" "$APP_BUNDLE"
codesign --verify --deep --strict "$APP_BUNDLE" || die "the signed bundle does not verify"

notarize () {          # $1 = file to submit, $2 = json report to keep
  local creds attempt status
  if [ -n "$NOTARY_KEY" ]; then
    creds=(--key "$NOTARY_KEY" --key-id "$NOTARY_KEY_ID" --issuer "$NOTARY_ISSUER")
  else
    creds=(--keychain-profile "$NOTARY_PROFILE")
  fi
  # Apple's upload endpoint drops a 230 MB body on a slow link (abortedUpload /
  # connectTimeout). That is a transfer, not a rejection, so it is retried;
  # only a non-Accepted verdict ends the release.
  for attempt in 1 2 3 4 5; do
    xcrun notarytool submit "$1" "${creds[@]}" --wait \
      --output-format json > "$2" 2> "$2.err" || true
    status="$("$PY" -c 'import json,sys;print(json.load(open(sys.argv[1])).get("status",""))' "$2" 2>/dev/null || echo "")"
    [ -n "$status" ] && break
    printf '   the upload did not finish (attempt %s), trying again\n' "$attempt"
    sleep 20
  done
  [ -n "$status" ] || die "notarytool could not submit $1 - the report is $2"
  printf '   verdict: %s\n' "$status"
  NOTARY_STATUS="$("$PY" -c 'import json,sys;print(json.load(open(sys.argv[1]))["status"])' "$2" 2>/dev/null || echo unknown)"
  [ "$NOTARY_STATUS" = "Accepted" ] \
    || die "Apple did not accept $1 ($NOTARY_STATUS) - the report is $2"
  printf '   accepted: %s\n' "$(basename "$1")"
}

step "notarize  the application"
WORK="$(mktemp -d)"
ditto -c -k --keepParent "$APP_BUNDLE" "$WORK/app.zip"
notarize "$WORK/app.zip" "$WORK/app.json"
xcrun stapler staple "$APP_BUNDLE" || die "the notarization ticket would not staple to the app"
xcrun stapler validate "$APP_BUNDLE" || die "the app does not carry a valid ticket"

# Tauri's disk image was made before any of this, from the unsigned bundle, so it
# is thrown away and rebuilt from the stapled app - otherwise the DMG would ship
# the one thing that stops it opening.
step "build  the disk image again, from the stapled application"
rm -f "$DMG"
mkdir -p "$WORK/dmg"
ditto "$APP_BUNDLE" "$WORK/dmg/RealBook Navigator.app"
ln -s /Applications "$WORK/dmg/Applications"
hdiutil create -quiet -volname "RealBook Navigator" -srcfolder "$WORK/dmg" \
  -ov -format UDZO "$DMG" || die "the disk image would not build"
codesign --force --timestamp --sign "$SIGN_ID" "$DMG"

step "notarize  the disk image"
notarize "$DMG" "$WORK/dmg.json"
xcrun stapler staple "$DMG" || die "the notarization ticket would not staple to the disk image"
xcrun stapler validate "$DMG" || die "the disk image does not carry a valid ticket"

step "gate   Gatekeeper accepts what will be installed"
GATE="$(spctl -a -vvv -t exec "$APP_BUNDLE" 2>&1 || true)"
printf '%s\n' "$GATE" | sed 's/^/   /'
printf '%s\n' "$GATE" | grep -q 'source=Notarized Developer ID' \
  || die "Gatekeeper does not accept the bundle, so it will not open on another Mac"
rm -rf "$WORK"

# ---- install ---------------------------------------------------------------
step "install into /Applications"
ditto "$APP_BUNDLE" "/Applications/RealBook Navigator.app"
printf '   %s\n' "/Applications/RealBook Navigator.app ($(du -sh "/Applications/RealBook Navigator.app" | cut -f1), version $VERSION)"

# ---- publish (printed, never performed) ------------------------------------
step "publish (run these yourself - this script does not push or tag)"
cat <<EOF
   git push origin HEAD:master
   git tag -a v$VERSION -m "RealBook Navigator v$VERSION"
   git push origin v$VERSION

artifacts
   $APP_BUNDLE
   $DMG
   /Applications/RealBook Navigator.app

macOS only. No hosted runner builds Windows, so there is no Windows installer
until a build is done on a Windows machine.
EOF
