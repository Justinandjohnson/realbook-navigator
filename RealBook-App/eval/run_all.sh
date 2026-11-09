#!/bin/zsh
# run_all.sh - the whole evaluation, in one command.
#
#   1. test_app.py   - the app's own unit/contract suite (in-process)
#   2. eval_api.py   - every HTTP endpoint, warm, with latency percentiles
#   3. eval_cold.py  - every cached endpoint on a cold cache + app liveness
#   4. eval_tools.js - every coach tool driven through the real browser
#
# Usage:  eval/run_all.sh            (assumes the app is up on :8900)
#         BASE=http://127.0.0.1:9000 eval/run_all.sh

set -u
PY=/opt/homebrew/bin/python3
HERE=${0:a:h}
APP=${HERE:h}
BASE=${BASE:-http://127.0.0.1:8900}

cd "$APP" || exit 2

if ! curl -sf -o /dev/null "$BASE/api/index"; then
  echo "!! app is not answering at $BASE — start it first:"
  echo "   launchctl kickstart -k gui/\$(id -u)/com.jjohnson.realbook"
  exit 2
fi

fails=0
run() {
  echo
  echo "==================== $1 ===================="
  shift
  "$@" || fails=$((fails+1))
}

# keys live in the launchd plist; the suite needs them exported
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist 2>/dev/null)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist 2>/dev/null)

run "test_app.py (contract suite)"  $PY test_app.py
run "eval_api.py (all endpoints)"   $PY eval/eval_api.py --base "$BASE"
run "eval_cold.py (cold paths)"     $PY eval/eval_cold.py --base "$BASE"
run "eval_tools.js (coach tools)"   node eval/eval_tools.js --url "$BASE/?inst=Eb"

echo
if [ "$fails" -eq 0 ]; then
  echo "ALL SUITES PASSED"
else
  echo "$fails SUITE(S) REPORTED PROBLEMS"
fi
exit $fails