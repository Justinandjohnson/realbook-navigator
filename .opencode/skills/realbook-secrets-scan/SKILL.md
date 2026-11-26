---
name: realbook-secrets-scan
description: Prove a built RealBook Navigator bundle carries no live API key and no token. Use before shipping or publishing, or when asked to scan a build or the bundle for secrets.
license: MIT
metadata:
  author: realbook
  version: "1.0"
---

# RealBook Navigator — the secrets scan

One script: `RealBook-App/src-tauri/scripts/scan-for-secrets.sh <path> [<path> ...]`

It searches each path for **the two live key values** and **any `sk-…` token**,
and lists any `keys.json` / `.env` file it finds. The values are read at run
time — on macOS from `~/Library/LaunchAgents/com.jjohnson.realbook.plist`, off
macOS from `OPENAI_API_KEY` / `OPENROUTER_API_KEY` in the environment — into a
mode-600 file that is **never printed** and is removed when the script exits.

## What a release scans

```sh
cd /Users/jjohnson/Jazz
RealBook-App/src-tauri/scripts/scan-for-secrets.sh \
  "RealBook-App/src-tauri/target/release/bundle/macos/RealBook Navigator.app" \
  "RealBook-App/src-tauri/target/release/bundle/macos/RealBook Navigator.app/Contents/MacOS/realbook-server" \
  "RealBook-App/src-tauri/target/release/bundle"
```

Those are the same three paths `release.sh` scans: the application bundle, the
embedded sidecar, and the whole bundle tree.

## Reading the result

Per path it prints one count each:

```
== <path> ==
   live-key matches : 0
   sk- token matches: 0
   files named keys.json/.env in the tree: 0
```

- **Clean** is `RESULT: no API keys found in any scanned path.` with every count
  at 0, and exit status 0.
- **A hit** is `RESULT: KEYS FOUND - see the files listed above.` with a
  non-zero count; exit status non-zero. Stop — do not ship that build.
- **A scan that could not read its patterns** prints
  `ABORT: no key values were available - the scan would be meaningless` and
  exits 2. That is **not** a clean result: it means the plist (or the
  environment) carried no value to search for. Fix that before trusting a green
  line.

Never print a key value, and never copy one out of the plist. The script's whole
design is that the values exist only inside its mode-600 pattern file for the
length of the run.
