# Proposal

## Why

The coach's ability to act is described in one flat list of 58 tools that every
surface receives whole. That is three problems at once.

First, the same function is described in three places — the tool schema in
`server.py`, the handler in `static/index.html`, and the prose in
`COACH_INSTRUCTIONS` that explains when to use it. Adding a capability means
editing all three, and a description that drifts from its handler is a tool the
model calls and the page cannot run.

Second, every surface gets everything. The in-app voice session, the
header-gated `remote.py` bridge and any MCP client all receive the same 58
schemas, whether or not the surface can carry them. A measured cost follows:
instructions plus schemas are **40,635 characters, 78.1 % of the 52,000-character
Realtime gate**. Only 11,365 characters remain, so the next capability added by
paste would breach it and no session would start at all.

Third, the failure is silent. Nothing today fails when the payload grows, and
nothing fails when a schema carries a pattern the provider rejects. A proven
example from a sibling project: one Unicode-class regex in one tool's pattern
made **every** Realtime session fail with "Failed to create Realtime token".
RealBook's schemas currently carry no patterns at all, which is luck rather than
a guarantee.

## What Changes

- One catalog module describes every coach action exactly once: its name, the
  surfaces that may use it, its typed parameters, and the contract it calls.
  `server.py`'s `COACH_TOOLS` and the page's dispatcher both read from it, so a
  description and its handler cannot drift apart.
- Per-surface filtering: the catalog answers for `voice`, `claude` and `codex`,
  and each surface receives only its own tools. Voice is the trimmed set; the
  bridges may carry more.
- The catalog states which tools a surface cannot run, and those tools are left
  out rather than offered and refused.
- The 52,000-character gate becomes a test: the realtime payload (instructions
  plus filtered schemas) must measure under a declared budget, and the test names
  the number rather than merely passing.
- Patterns are forbidden in tool parameters, checked by the same test, because a
  Unicode-class pattern is a whole-surface outage.
- Parity is asserted: every catalog entry reachable on a surface it declares, no
  duplicate names within a surface, and no handler on the page without a catalog
  entry.
- Refusals stay plain sentences, as everywhere else in this app.

## Capabilities

### New Capabilities

- `tool-surfaces`: one catalog describing every coach action once, adapted per
  surface, measured against a hard prompt budget.

### Modified Capabilities

None. `openspec/specs/` holds no archived capability.

## Impact

- Added: `RealBook-App/tools/__init__.py`, `RealBook-App/tools/catalog.py`,
  `openspec/changes/tool-surfaces/**`.
- Modified: `RealBook-App/server.py` (`COACH_TOOLS` and `_realtime_tools()` read
  the catalog; `/api/realtime/session` sends the voice surface), `RealBook-App/test_app.py`
  (budget, parity and no-pattern checks), and — only where a tool's surface set
  requires it — `RealBook-App/static/index.html`.
- Dependencies: none added.
- Unchanged: every tool's behaviour, the live routes' responses, the ear, the map,
  and the drill sync.
