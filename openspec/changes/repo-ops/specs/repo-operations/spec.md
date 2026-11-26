# Spec Delta

> **Superseded in part by the `local-release` change.** The label-triggered hosted agent described
> here cannot run on this account (the runner minutes are refused), and its workflow was removed. The
> loop that does work is local: the issue is handed to a local agent session, which opens a pull
> request. Everything else in this delta — the crash reporting, the structured intake, the
> dependency updates — stands.

## Purpose

How RealBook Navigator runs itself once people other than the owner use it: crashes file an issue,
reports arrive structured, dependencies keep themselves current, and a labelled issue can be handed
to a coding agent that opens a pull request for review.

## ADDED Requirements

### Requirement: Opt-in crash and error reporting

The system SHALL initialise its error-reporting SDK only when the environment variable
`REALBOOK_SENTRY_DSN` is set to a non-empty value, and MUST NOT initialise it otherwise. The system
MUST NOT contain any hardcoded DSN, token or key, and MUST NOT print the DSN.

#### Scenario: Reporting is off by default

- **WHEN** the server starts and `REALBOOK_SENTRY_DSN` is unset or empty
- **THEN** the error-reporting SDK is neither initialised nor imported, and the server behaves
  exactly as it does without this capability

#### Scenario: Reporting is on when a DSN is configured

- **WHEN** the server starts with `REALBOOK_SENTRY_DSN` set to a valid DSN
- **THEN** the SDK is initialised with the FastAPI integration and an unhandled exception reaching
  a 5xx response is reported

#### Scenario: No credential in the repository

- **WHEN** the repository is searched for a DSN or API key
- **THEN** no such value is present in any committed file, and the place to create the DSN is
  documented

### Requirement: Structured issue intake

The repository SHALL provide GitHub issue forms for a bug report and a feature request, plus an
issue-template configuration, so a report arrives with the fields needed to act on it.

#### Scenario: Filing a bug

- **WHEN** a user opens a new issue and chooses the bug form
- **THEN** they are prompted for a description of what happened, the steps to reproduce, what they
  expected, the app version, and their operating system

#### Scenario: Blank issues are directed

- **WHEN** a user opens a new issue
- **THEN** the configuration offers the bug and feature forms and disables a blank issue

### Requirement: Dependency updates

The repository SHALL configure automated dependency updates for every package ecosystem the
repository actually contains.

#### Scenario: Covered ecosystems

- **WHEN** the dependency configuration is read
- **THEN** it covers pip and cargo, and does not claim an ecosystem the repository has no manifest
  for

#### Scenario: Updates are proposed as pull requests

- **WHEN** a dependency has a newer version
- **THEN** the update is opened as a pull request against the default branch for review

### Requirement: The self-management loop

The repository SHALL document the loop by which a report becomes a reviewed change: a user reports,
the report is triaged, a labelled issue is handed to a coding agent, the agent opens a pull request,
CI and review run, and the owner approves. The document SHALL name one agent-on-label tool and the
inputs that connect it to a key.

#### Scenario: A labelled issue reaches an agent

- **WHEN** an issue is given the agent trigger label
- **THEN** the named agent-on-label tool runs against that issue and can open a pull request

#### Scenario: The loop is inert until enabled

- **WHEN** the agent's key is not configured
- **THEN** the workflow does not run and no change is made to the repository
