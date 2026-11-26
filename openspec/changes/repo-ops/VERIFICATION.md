# Verification — repo-ops

Branch `feat/repo-ops`, worktree
`/private/var/folders/yw/tx9qqfxj45s_30c1whfw6fbm0000gr/T/opencode/rb-wt-ops`, branched from tag
`v0.1.0` (HEAD `0db9927`). Nothing merged to `master`; the main tree and the live LaunchAgent
(`com.jjohnson.realbook`, port 8900) were not touched.

## OpenSpec

`openspec validate repo-ops --strict` → **Change 'repo-ops' is valid**.

## Error reporting is additive and inert by default

- **Off:** importing the worktree `server.py` with `REALBOOK_SENTRY_DSN` unset →
  `SENTRY_ACTIVE = False`, `"sentry_sdk" in sys.modules == False`. The SDK is never imported.
- **On:** importing with `REALBOOK_SENTRY_DSN` set → `SENTRY_ACTIVE = True`, `sentry_sdk` imported.
  The guard fires exactly on the presence of the DSN.
- **No credential committed:** the repo-wide secret scan
  (`src-tauri/scripts/scan-for-secrets.sh`, using the two live key values from the plist as
  patterns) reports `live-key matches: 0`, `sk- token matches: 0`, `keys.json/.env files: 0`, and
  `RESULT: no API keys found in any scanned path`. `server.py` contains only the DSN *placeholder*
  in a comment and the env-var name in code.

## App behaviour unchanged

- Repo `test_app.py` (as instructed, with `REALBOOK_HOME`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`
  exported from `~/Library/LaunchAgents/com.jjohnson.realbook.plist`) → prints **ALL PASS**.
- The same suite run against **the edited worktree `server.py`** (a throwaway copy of `test_app.py`
  with its hardcoded path repointed) → **ALL PASS**.
- The edited server started for real on a spare port with reporting OFF:
  `PORT=8799 REALBOOK_HOME=/Users/jjohnson/Jazz python3 server.py` →
  `/` = 200, `/api/index` = 200 (`total 1517`), and the run log contains **no** `sentry` reference.

## YAML

All five added YAML files parse with a real parser (PyYAML `safe_load`):
`dependabot.yml`, `ISSUE_TEMPLATE/{bug,feature,config}.yml`, `workflows/claude.yml`.
Dependabot ecosystems parse to `['pip', 'cargo', 'github-actions']` — no `npm`, because a repo-wide
search found no `package.json`.

## The agent-on-label tool (verified against its own docs)

`anthropics/claude-code-action@v1`, triggered by `label_trigger: "ai-fix"` on
`issues: types: [labeled]`, authenticated by `secrets.ANTHROPIC_API_KEY`. Verified against the
action's own `docs/usage.md` on `main` (accessed 2026-11-25), which documents `label_trigger` as
"The label name that triggers the action when applied to an issue".

## Git remote / push

- `git remote -v` → `origin https://github.com/Justinandjohnson/realbook-navigator.git`.
- `gh auth status` → logged in to github.com as **Justinandjohnson** with `repo` and `workflow`
  scopes (a second account, `Jaycodestoo`, has an invalid token and is inactive).
- `gh repo view` confirms the remote is a real, non-empty **private** repository.
- `git push --dry-run origin feat/repo-ops` → `* [new branch] feat/repo-ops -> feat/repo-ops`
  (exit 0). **A push is possible with the current credentials.** It was deliberately NOT performed,
  to avoid publishing a branch while parallel work is in flight; the owner can run the real push.

## Unverified (and why)

- **A live Sentry DSN** — none was created (that is a credentialed, owner-only action). The
  initialisation path is proven with a syntactically valid placeholder DSN; real event delivery to
  Sentry is not exercised.
- **The agent actually running** — it needs a repository secret (`ANTHROPIC_API_KEY`) and the
  `ai-fix` label, both owner-only and neither present. The workflow is inert until then.
- **Dependabot actually opening PRs** — it only runs once this configuration is on the default
  branch of the real repository.
- **GitHub issue forms rendering** — they render only on the remote once pushed/merged.
