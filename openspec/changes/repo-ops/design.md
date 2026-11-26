# Design

## D1 — Error reporting: Sentry Python SDK, pinned against its own current docs

**Choice:** `sentry-sdk` initialised in `server.py`, guarded by `REALBOOK_SENTRY_DSN`.

**Why this one.** It is the only candidate that is (a) a first-class FastAPI integration with the
instrumentation already written, and (b) verified against the vendor's own live docs rather than
memory. The FastAPI integration page states that in FastAPI the `FastApiIntegration` and
`StarletteIntegration` are enabled automatically once `sentry_sdk.init()` runs, that all unhandled
exceptions reaching a 5xx are captured with request data attached, and that the reportable status
codes are configurable via `failed_request_status_codes`. Requirements checked: Python 3.7+ (this
app runs `/opt/homebrew/bin/python3`), FastAPI 0.79.0+ (SDK <3.0) / 0.85.0+ (SDK 3.0+). Source:
`https://docs.sentry.io/platforms/python/integrations/fastapi/`.

**Why it is additive and honest.** The whole block is inside `if (os.environ.get("REALBOOK_SENTRY_DSN")
or "").strip():` and the import is inside that guard, so when the variable is unset nothing is
imported, nothing is initialised, and the server behaves exactly as it does today. This is the
"one method, no fallback" rule: reporting is either genuinely on (DSN present) or genuinely off
(DSN absent) — there is no half-configured middle state.

**Where the DSN comes from.** A Sentry project. `sentry.io` → create an organisation → create a
project of platform **Python / FastAPI** → the project's settings expose a **Client Keys (DSN)**
value of the form `https://<key>@o<orgId>.ingest.sentry.io/<projectId>`. That value is set as
`REALBOOK_SENTRY_DSN` (environment, or the existing `keys.json`), never committed.

**Alternatives considered.** PostHog error tracking is present in this environment but its Python
error-tracking path is not the vendor's documented first-class FastAPI integration to the same
degree; Sentry is the named candidate and the one with a verifiable FastAPI guide. `traces_sample_rate`
is deliberately left at `0.0` (errors only) so this change adds no performance product and no cost
beyond error events.

## D2 — Issue intake: GitHub issue **forms** (`.yml`), not legacy Markdown templates

Forms render required inputs, dropdowns and validation, so a report arrives structured. Legacy
Markdown templates are free text and produce exactly the unusable reports this change exists to
remove. `config.yml` disables blank issues and points at the discussion/help paths.

## D3 — Dependabot scope: pip + cargo only

The repository has `RealBook-App/requirements`-style Python deps and `RealBook-App/src-tauri/Cargo.toml`
but **no `package.json`** (verified by search). Adding an `npm` ecosystem entry for a package
manager the repo does not use produces a bot that never runs and a false claim in the config, so it
is omitted by evidence, not by omission.

## D4 — The agent-on-label tool: `anthropics/claude-code-action@v1`

**Choice:** the Anthropic Claude Code GitHub Action, triggered by a label.

**Why.** It is a general-purpose, self-hosted action that "can answer questions and implement code
changes … detects when to activate … whether responding to @claude mentions, issue assignments, or
executing automation tasks", and its inputs include a first-class **`label_trigger`**: "The label
name that triggers the action when applied to an issue". That is the exact primitive this task
asks for — a labelled issue handed to an agent — exposed as a documented input rather than a
hand-rolled `if:` on event payloads. It runs on the repository's own runner; only the model call
leaves. Verified against the action's own `docs/usage.md` on `main` (accessed 2026-11-25).

**Wiring (two lines that matter).**

```yaml
on:
  issues:
    types: [labeled]
...
- uses: anthropics/claude-code-action@v1
  with:
    anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
    label_trigger: "ai-fix"
```

The workflow file is committed so the plumbing is reviewable, but the loop is **off until** (1) the
repository secret `ANTHROPIC_API_KEY` exists and (2) an issue carries the `ai-fix` label. Turning
it on is a key, not a code change.

## D5 — Isolation and additive posture

All work happens in the git worktree
`/private/var/folders/yw/tx9qqfxj45s_30c1whfw6fbm0000gr/T/opencode/rb-wt-ops` on branch
`feat/repo-ops`, branched from tag `v0.1.0`, so the live app and any parallel work are untouched.
Nothing merges to `master`. The one code file touched (`server.py`) gains one guarded block.
