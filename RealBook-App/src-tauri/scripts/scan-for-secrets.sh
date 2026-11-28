#!/bin/bash
# Prove that the shipped application contains no API keys.
#
# It reads the live key VALUES into a private pattern file (mode 600) that is
# never printed and is shredded on exit, then searches the given paths for those
# exact values and for any OpenAI-style `sk-...` token. Only file names and
# counts are printed - never a value.
#
# The values come from the LaunchAgent plist on macOS, or from the environment
# everywhere else (on Windows and in CI there is no plist; CI passes
# OPENAI_API_KEY / OPENROUTER_API_KEY in from repository secrets). If neither
# source yields a value the scan refuses to run rather than report a clean
# bundle it never checked.
#
# Usage:  scan-for-secrets.sh <path> [<path> ...]
set -uo pipefail

PLIST="$HOME/Library/LaunchAgents/com.jjohnson.realbook.plist"
PAT="$(mktemp -t rbkeys.XXXXXX)"; chmod 600 "$PAT"
trap 'rm -f "$PAT"' EXIT

# One explicit branch, chosen by platform: the plist where there is one, the
# environment where there is not.
PLIST_READABLE=0
if [ "$(uname -s)" = "Darwin" ] && [ -x /usr/libexec/PlistBuddy ] && [ -r "$PLIST" ]; then
  PLIST_READABLE=1
fi

: >"$PAT"
for K in OPENAI_API_KEY OPENROUTER_API_KEY; do
  if [ "$PLIST_READABLE" = 1 ]; then
    V="$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:$K" "$PLIST" 2>/dev/null || true)"
  else
    case "$K" in
      OPENAI_API_KEY)     V="${OPENAI_API_KEY:-}" ;;
      OPENROUTER_API_KEY) V="${OPENROUTER_API_KEY:-}" ;;
    esac
  fi
  [ -n "$V" ] && printf '%s\n' "$V" >>"$PAT"
done
if [ "$PLIST_READABLE" = 1 ]; then
  echo "key values read from the LaunchAgent plist"
else
  echo "key values read from the environment (no readable LaunchAgent plist on $(uname -s))"
fi
npat="$(grep -c . "$PAT" || true)"
if [ "$npat" -lt 1 ]; then
  echo "ABORT: no key values were available - the scan would be meaningless"
  exit 2
fi
echo "pattern file holds $npat non-empty key value(s) (values never printed)"
echo
echo "secrets scan: two live key values + any sk- token, searched over:"
for p in "$@"; do echo "  $p"; done
echo

fail=0
for p in "$@"; do
  hits=$(grep -rlF -f "$PAT" "$p" 2>/dev/null | grep -v "/$" || true)
  n=$(printf '%s' "$hits" | grep -c . || true)
  sk=$(grep -rEoI --exclude-dir=target '(^|[^A-Za-z0-9_])sk-[A-Za-z0-9_-]{20,}' "$p" 2>/dev/null | wc -l | tr -d ' ')
  keyfiles=$(find "$p" \( -name 'keys.json' -o -name '.env' -o -name '.env.*' \) 2>/dev/null | head -20)
  nk=$(printf '%s' "$keyfiles" | grep -c . || true)
  echo "== $p =="
  echo "   live-key matches : $n"
  [ "$n" != "0" ] && { printf '%s\n' "$hits" | sed 's/^/     /'; fail=1; }
  echo "   sk- token matches: $sk"
  [ "$sk" != "0" ] && fail=1
  echo "   files named keys.json/.env in the tree: $nk"
  [ "$nk" != "0" ] && { printf '%s\n' "$keyfiles" | sed 's/^/     /'; }
done

echo
if [ "$fail" = "0" ]; then
  echo "RESULT: no API keys found in any scanned path."
else
  echo "RESULT: KEYS FOUND - see the files listed above."
fi
exit "$fail"
