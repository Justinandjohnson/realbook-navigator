# Tasks

## 1. OpenSpec change (before any code)

- [x] 1.1 Author `openspec/changes/repo-ops/` (proposal.md, design.md, tasks.md, specs/repo-operations/spec.md) and pass `openspec validate repo-ops --strict`

## 2. Error reporting that files an issue

- [x] 2.1 Add one guarded block to `RealBook-App/server.py` that initialises the Sentry SDK only when `REALBOOK_SENTRY_DSN` is set; verify with `grep` that no DSN literal is committed and that the block is inert when the variable is unset
- [x] 2.2 Record `sentry-sdk` as an optional runtime dependency so a packaging step can include it; verify the server still imports with the variable unset and the package absent
- [x] 2.3 Document where to create the DSN (a Sentry Python/FastAPI project) and that it is set as `REALBOOK_SENTRY_DSN`, never committed

## 3. GitHub issue intake

- [x] 3.1 Add `.github/ISSUE_TEMPLATE/bug.yml` (issue form: what happened, steps, expected, app version, OS)
- [x] 3.2 Add `.github/ISSUE_TEMPLATE/feature.yml` (issue form: the problem, the idea, alternatives)
- [x] 3.3 Add `.github/ISSUE_TEMPLATE/config.yml` (blank issues disabled)
- [x] 3.4 Parse all three YAML files with a real parser to prove they are valid

## 4. Dependency hygiene

- [x] 4.1 Add `.github/dependabot.yml` covering pip and cargo; confirm by search that the repo has no `package.json`, so npm is correctly omitted
- [x] 4.2 Parse `dependabot.yml` to prove it is valid YAML with the expected ecosystems

## 5. The self-management loop

- [x] 5.1 Add `.github/AGENTS.md` describing report → triage → label → agent → PR → CI → review → approve
- [x] 5.2 Name the one agent-on-label tool (`anthropics/claude-code-action@v1`), verified against its own docs, with the `label_trigger` input and the `ANTHROPIC_API_KEY` secret
- [x] 5.3 Add the inert `.github/workflows/claude.yml` so the wiring is reviewable before the key exists

## 6. Verification

- [x] 6.1 `openspec validate repo-ops --strict` reports valid
- [x] 6.2 `test_app.py` prints `ALL PASS` with the LaunchAgent's environment exported
- [x] 6.3 Prove the server starts and serves with reporting OFF (no DSN)
- [x] 6.4 Parse every YAML added
- [x] 6.5 Report git remote / `gh auth status` honestly, including whether a push is possible
