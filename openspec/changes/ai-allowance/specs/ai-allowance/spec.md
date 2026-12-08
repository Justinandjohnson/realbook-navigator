# ai-allowance

## ADDED Requirements

### Requirement: Everyone starts with about a dollar of coach time

Each visitor SHALL have an allowance of `REALBOOK_ALLOWANCE_CENTS` cents, defaulting to
100, recorded beside the identity that visitor already has. The allowance MUST persist
across sessions and MUST NOT be shared between visitors. The owner on this machine SHALL
never be metered.

#### Scenario: A new visitor has a full allowance

- **WHEN** a visitor with no allowance record asks for `/api/allowance`
- **THEN** the answer is `200` with `cap_cents` equal to the configured amount
- **AND** `spent_cents` is `0` and `left_cents` equals `cap_cents`

#### Scenario: Two visitors do not share one allowance

- **WHEN** one visitor spends and a different visitor asks for `/api/allowance`
- **THEN** the second visitor's `spent_cents` is `0`

#### Scenario: This machine is not charged for itself

- **WHEN** a request arrives from loopback
- **THEN** `/api/allowance` reports `"owner": true` and the visitor record is untouched

### Requirement: Usage is priced from what the turn actually reported

A reported turn SHALL be priced from its token counts at the published per-million rates.
Money MUST be stored as integer micro-dollars. A turn without usage MUST be skipped, and
any single count above the sane ceiling MUST be clamped before pricing.

#### Scenario: A spoken turn costs what it used

- **WHEN** `/api/allowance/report` carries 10 000 audio input tokens and 20 000 audio
  output tokens
- **THEN** `spent_micros` grows by `10000 * 32 + 20000 * 64` micro-dollars
- **AND** `left_cents` falls by the rounded cent value

#### Scenario: A turn with no usage moves nothing

- **WHEN** the report carries no token counts
- **THEN** the answer is `200` and `spent_micros` is unchanged

#### Scenario: An absurd count is clamped, not trusted

- **WHEN** the report carries a token count above the ceiling
- **THEN** it is clamped to the ceiling before pricing

### Requirement: When the allowance is gone, the coach says so

`/api/realtime/session` MUST refuse to mint a credential once the allowance is spent,
answering `402` with `allowance_exhausted`, and the page MUST show what happened and the
key field rather than a silent failure. A visitor who saved their own key MUST NOT be
metered or refused.

#### Scenario: An empty allowance stops the voice session

- **WHEN** a visitor whose `left_cents` is `0` asks for `/api/realtime/session`
- **THEN** the answer is `402` with `"allowance_exhausted": true`
- **AND** no ephemeral credential is minted

#### Scenario: Your own key is not metered

- **WHEN** a visitor with a saved key reports usage
- **THEN** their allowance is unchanged
- **AND** `/api/allowance` reports `"own_key": true`

### Requirement: The allowance never reveals or spends a key

No allowance response SHALL contain a key or a fragment of one, and the check MUST NOT
require reading any key beyond whether the asker has their own.

#### Scenario: The report is about money only

- **WHEN** `/api/allowance` answers
- **THEN** the body has no `sk-` token and no key field
