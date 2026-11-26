#!/bin/bash
# Prove that the shipped application contains no API keys.
#
# It reads the live key VALUES straight out of the LaunchAgent plist into a
# private pattern file (mode 600) that is never printed and is shredded on exit,
# then searches the given paths for those exact values and for any OpenAI-style
# `sk-...` token. Only file names and counts are printed - never a value.
#
# Usage:  scan-for-secrets.sh <path> [<path> ...]
set -uo pipefail

PLIST="$HOME/Library/LaunchAgents/com.jjohnson.realbook.plist"
PAT="$(mktemp -t rbkeys.XXXXXX)"; chmod 600 "$PAT"
trap 'rm -f "$PAT"' EXIT

: >"$PAT"
for K in OPENAI_API_KEY OPENROUTER_API_KEY; do
  V="$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:$K" "$PLIST" 2>/dev/null || true)"
  [ -n "$V" ] && printf '%s\n' "$V" >>"$PAT"
done
npat="$(grep -c . "$PAT" || true)"
if [ "$npat" -lt 1 ]; then
  echo "ABORT: no key values could be read from the plist - the scan would be meaningless"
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
  sk=$(grep -rEo 'sk-[A-Za-z0-9_-]{20,}' "$p" 2>/dev/null | wc -l | tr -d ' ')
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
