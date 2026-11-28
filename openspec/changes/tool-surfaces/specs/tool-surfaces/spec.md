# Spec Delta

## Purpose

One weapon set, three doors. The coach's actions are described once, in one
catalog, and each surface — the in-app voice session, a Claude run, a Codex run —
receives only the tools it can actually drive, under a budget the provider
enforces. This delta turns three drifting lists into one contract.

## ADDED Requirements

### Requirement: Every coach action is described exactly once

The system SHALL describe each coach action in a single catalog that carries its
name, its parameters, the surfaces allowed to use it, and the contract the page
runs for it. The tool schemas offered to a model and the page's own handler table
SHALL both be derived from that catalog, so a description and its handler cannot
describe different things.

#### Scenario: A tool's description has one home
- **WHEN** a coach action's description is read
- **THEN** it comes from the catalog, and the schema sent to the model and the
  handler the page runs agree on the tool's name and parameters

#### Scenario: No handler without a catalog entry
- **WHEN** the page can run a tool
- **THEN** a catalog entry exists for it, and the check fails if one is added
  without the other

### Requirement: A surface receives only its own tools

The catalog SHALL answer for each named surface — voice, claude and codex — and
the session built for a surface SHALL contain only the tools that surface
declares. A tool that a surface cannot drive SHALL be left out of that surface
rather than offered and refused.

#### Scenario: The voice session is the filtered set
- **WHEN** a realtime session is created
- **THEN** the tools it offers are exactly the voice surface's tools, and a tool
  the voice surface does not declare is absent

#### Scenario: A bridge may carry more
- **WHEN** a bridge surface is asked for its tools
- **THEN** it receives its own declared set, which may be larger than the voice
  set, and no tool appears twice

### Requirement: The realtime payload stays inside its budget

The system SHALL keep the realtime session payload — the shared instructions
plus the voice surface's schemas — at or under a declared character budget, and
SHALL fail a check naming the measured number when it does not, rather than
letting the session fail at the provider.

#### Scenario: The budget is measured, not assumed
- **WHEN** the budget check runs
- **THEN** it reports the measured character count and the budget, and passes
  only when the count is at or under it

#### Scenario: Growth is caught before a session is attempted
- **WHEN** a change would push the payload past the budget
- **THEN** the check fails with the measured number, before any session is
  created

### Requirement: Tool parameters carry no regular expressions

A tool's parameter definition SHALL NOT carry a pattern, because a provider can
reject one pattern with a character class and refuse every session on that
surface. Checking SHALL be part of the same budget check.

#### Scenario: No pattern in any parameter
- **WHEN** the parameter definitions of the offered tools are inspected
- **THEN** none carries a regular expression, and a check asserts it

#### Scenario: A pattern is refused before it ships
- **WHEN** a parameter is given a pattern
- **THEN** the check fails and names the tool

### Requirement: Every declared tool is reachable and refusals are plain

Each catalog entry SHALL be reachable on every surface it declares, and a request
for a tool a surface does not have SHALL be refused in one plain sentence naming
what that surface offers, never with a traceback and never by silently running
something else.

#### Scenario: The declared set runs
- **WHEN** a surface's tools are requested
- **THEN** every name in that set resolves to a catalog entry and a handler

#### Scenario: An unknown tool is refused plainly
- **WHEN** a caller asks a surface for a tool it does not offer
- **THEN** the refusal is one sentence naming the surface and what it offers
