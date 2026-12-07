# Own keys, one instance

## Why

`https://realbook.lyokoandco.com` is now open to anyone. Everyone who opens it spends the
owner's OpenAI credit, and the settings screen writes a single `keys.json` for the whole
process — so one visitor pasting their own key would replace the owner's key for everyone,
and deleting it would break the owner's app.

## What changes

A key saved by a visitor belongs to that visitor. It is written to their own folder, read
back only for their own requests, and used to mint their realtime session and judge their
takes. The owner keeps the root `keys.json` and the environment exactly as they are today.

## Impact

- `RealBook-App/server.py`: `_key_file_for_who()`, `_key_value(name)`, the settings report,
  the settings writer, and every place a key is read.
- `RealBook-App/audition.py`: takes the resolved key from the caller instead of the
  environment.
- `RealBook-App/static/index.html`: the settings pane says whose key it is.
- Suite guards: a visitor's key never lands in the owner's file, and the owner's key is
  never returned by the report.

## Out of scope

Accounts, passwords, email, billing, and the per-visitor AI allowance (that is its own
change: `ai-allowance`).
