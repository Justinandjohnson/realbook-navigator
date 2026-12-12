# Running this instance

Three LaunchAgents keep the public app up on the owner's Mac. They live in
`~/Library/LaunchAgents/` and are **not** installed by the app bundle — this
folder is the source of truth for them, so a rebuild of the machine does not
have to rediscover how it was wired.

| Agent | What it does |
|---|---|
| `com.jjohnson.realbook` | runs `RealBook-App/server.py` on **:8900** (the tunnel's origin) |
| `com.jjohnson.realbook.tunnel` | runs `cloudflared tunnel run` for `realbook.lyokoandco.com` |
| `com.jjohnson.realbook.awake` | `caffeinate -i -m -s`, so the Mac does not idle-sleep and take the public URL down with it |

The packaged window is separate: it runs its own frozen server on **:8910** and
is launched by hand or from `/Applications`.

## The tunnel token is never in this repo

`com.jjohnson.realbook.tunnel.plist` carries a Cloudflare tunnel token in its
`ProgramArguments`. That token is a credential: fetch it from the Cloudflare
dashboard (Zero Trust -> Networks -> Tunnels -> `realbook` -> *Install
connector*) and write the plist on the machine, or keep the existing copy. It is
deliberately absent here.

Tunnel facts that are safe to record:

- tunnel name `realbook`, id `8af6c028-4b53-49c8-aed7-9b0cc2dfce4a`
- ingress `realbook.lyokoandco.com` -> `http://127.0.0.1:8900`
- DNS: proxied CNAME `realbook` -> `8af6c028-4b53-49c8-aed7-9b0cc2dfce4a.cfargotunnel.com`

## Restoring them on a fresh machine

```sh
cp deploy/com.jjohnson.realbook.awake.plist ~/Library/LaunchAgents/
cp deploy/com.jjohnson.realbook.plist       ~/Library/LaunchAgents/   # needs the real values
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.jjohnson.realbook.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.jjohnson.realbook.awake.plist
```

`com.jjohnson.realbook.plist` is the agent that holds `OPENAI_API_KEY`,
`OPENROUTER_API_KEY` and `GEMINI_API_KEY` in its `EnvironmentVariables`; the
server reads them from there. That file is also not in this repo, for the same
reason.

## Turning the keep-awake off

```sh
launchctl bootout gui/$(id -u)/com.jjohnson.realbook.awake
rm ~/Library/LaunchAgents/com.jjohnson.realbook.awake.plist
```

The Mac then follows `pmset` again (currently `sleep 10`), and the public URL
goes down whenever the machine sleeps.
