# How RealBook Navigator manages itself

This repository is run as a one-person project with an agent as the teammate. Everything below is
GitHub-native, so it works the same whether the owner is at the keyboard or not.

## The loop

```
user reports  ->  it arrives structured  ->  triage  ->  label the issue "ai-fix"
     ->  the coding agent picks it up  ->  it opens a pull request
     ->  CI + a review run  ->  you read the PR and approve  ->  merge
```

Each step is a real, verifiable thing in this repo:

1. **Report.** A user opens an issue through a form (`.github/ISSUE_TEMPLATE/`), so it arrives
   with the app version, OS, what happened, and how to reproduce — not a paragraph.
2. **Crash reports file themselves.** With `REALBOOK_SENTRY_DSN` set, an unhandled exception in the
   server becomes a Sentry issue. Link that issue into the report (or let Sentry's GitHub
   integration reference it) so the report carries the stack trace.
3. **Triage.** You read the report and decide. Labels: `bug` / `enhancement` (from the form),
   `triage` (unreviewed), `ai-fix` (**hand this to the agent**), `wontfix`.
4. **The agent.** Applying the **`ai-fix`** label runs the Claude Code Action (below) against the
   issue. It works in a branch and opens a **pull request**. It never pushes to `master`.
5. **CI + review.** The pull request runs the checks and a review pass.
6. **You approve.** Nothing merges without your approval. Reviewing a PR is the same as reviewing a
   teammate's.

## The agent-on-label tool: `anthropics/claude-code-action@v1`

The one current best tool for "a labelled issue is handed to a coding agent that opens a PR" is the
Anthropic **Claude Code Action**. It is a general-purpose action that answers questions and
implements changes, and — the reason it is the pick here — it has a **first-class label trigger**
input rather than a hand-rolled `if:` on event payloads:

| Input | Value | Meaning |
|---|---|---|
| `label_trigger` | `"ai-fix"` | run when this label is applied to an issue |
| `anthropic_api_key` | `${{ secrets.ANTHROPIC_API_KEY }}` | the one key that turns it on |

The wiring is committed at `.github/workflows/claude.yml` and fires on
`issues: types: [labeled]`. Verified against the action's own `docs/usage.md` (2026-11-25):

- `label_trigger` — "The label name that triggers the action when applied to an issue".
- default trigger phrase is `@claude`, so a maintainer can also just comment `@claude fix this`.

### Turning the loop on (two things, both yours)

The workflow is **inert** until both exist — nothing runs and no change is made until then:

1. **Create the secret.** Repo → Settings → Secrets and variables → Actions → New repository
   secret → name `ANTHROPIC_API_KEY`, value an Anthropic API key (or use Bedrock / Vertex / a
   Claude Code OAuth token — see the action's `docs/cloud-providers.md`).
2. **Create the label and apply it.** Add a label named **`ai-fix`** to the repository, then put it
   on the issue you want handled.

> Only a repository admin can add the secret and the label. On a fork-based public repo, restrict
> who can trigger the agent; the action's `docs/security.md` covers `allowed_bots` and
> `allowed_non_write_users`.

### Prerequisite: Actions must be allowed to open PRs

Repo → Settings → Actions → General → **Workflow permissions** → allow read and write, and tick
**"Allow GitHub Actions to create and approve pull requests"** so the agent can open its PR.

## Why GitHub is the spine

Everything above is a file in this repository or a setting on it: the intake is `.github/`, the
crash reporter is one guarded block in `server.py`, the update bot is `dependabot.yml`, and the
agent is one workflow. Nothing depends on a laptop being awake except the app itself.
