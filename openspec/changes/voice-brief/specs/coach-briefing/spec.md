# Spec Delta

## Purpose

Give the voice coach one spoken, conversational move for the page that is open:
a short briefing of the tune, its key and form, what the chart shows and where the
player is in their practice — drawn only from state the app already holds, and
triggered by voice or by a single tap.

## ADDED Requirements

### Requirement: One tool briefs the open page

The coach SHALL expose exactly one tool, `brief_page`, that returns a short
briefing of the page that is open. The briefing SHALL cover the tune, its key and
form, what the chart shows, and the player's practice state, and every fact in it
SHALL come from state the app already holds (the screen summary, the machine-read
changes, the coach's written tune notes, the practice log, the annotations and the
transport). The tool SHALL be declared in the server's tool list and implemented
in the client, and the two lists MUST agree.

#### Scenario: Briefing an open chart

- **WHEN** the player asks to be briefed while a tune's chart is open
- **THEN** `brief_page` returns the tune, its key and form when known, what the
  chart shows, and the player's practice state, all read from the page on screen

#### Scenario: Nothing is open

- **WHEN** the player asks to be briefed and no chart or exercise page is open
- **THEN** the tool says plainly that nothing is open and names what IS on screen,
  rather than inventing a page

### Requirement: The briefing is spoken and brief

The briefing SHALL be conversational and SHALL be kept to one to three sentences
when spoken. It MUST NOT read the chart's chord changes aloud and MUST NOT read
the tool's own fields back word for word; the detail stays on the tool result and
the model says one or two lines about it.

#### Scenario: It does not read the changes aloud

- **WHEN** the coach gives the briefing for a page whose changes were read
- **THEN** the spoken briefing names the tune and its key and one thing that
  matters about the page or the practice, and does not recite the chord list

### Requirement: The control uses the existing voice session

A control in the voice dock SHALL ask the coach to brief the page through the
already-open realtime session. It SHALL NOT open a new transport or server route,
and it SHALL NOT open the microphone gate. When the session cannot be started it
SHALL say so plainly instead of silently doing nothing.

#### Scenario: Tapping the control

- **WHEN** the player taps the "Read me this page" control
- **THEN** the request goes over the existing realtime session and the coach
  answers with the spoken briefing, with the microphone still closed

#### Scenario: The session cannot start

- **WHEN** the realtime session cannot be started
- **THEN** the dock says so plainly and no turn is invented

### Requirement: The briefing never invents state

When the key or the form of the tune is not known from the app's own data, the
briefing SHALL leave it out rather than guess. A fact about what a book says SHALL
still come only from the library search, page read, contents search or notation
read, exactly as the rest of the coach already requires.

#### Scenario: Key or form unknown

- **WHEN** the tune has no machine-read key and no written coach notes
- **THEN** the briefing omits the key and form rather than stating one it cannot
  support
