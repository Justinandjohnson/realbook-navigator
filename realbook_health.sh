#!/bin/zsh
# Keep the RealBook app answering. If :8900 does not answer, kick the agent.
# launchd already has KeepAlive, but that only covers the process dying — it
# does not cover the process being alive yet stuck (or bound to the wrong port).
code=$(/usr/bin/curl -s -o /dev/null -w '%{http_code}' --max-time 6 http://127.0.0.1:8900/ 2>/dev/null)
if [ "$code" != "200" ]; then
  echo "$(date '+%Y-%m-%dT%H:%M:%S') not answering (got '$code') - restarting" >> /Users/jjohnson/Jazz/realbook_health.log
  /bin/launchctl kickstart -k "gui/$(id -u)/com.jjohnson.realbook"
fi
exit 0
