# Spec Delta

## Purpose

The drills are the books. What the player practises is a real page of a real
book on their shelf, chosen from the tune they have open, and shown beside it.

## ADDED Requirements

### Requirement: Practice is a real page of a real book

Every practice item the app offers SHALL name a book on the shelf and one of
that book's pages, and SHALL be servable as a page image from that book. The app
SHALL NOT offer a practice item built from generated notes with no page behind it.

#### Scenario: Every item can be shown
- **WHEN** the practice pane lists items for a tune
- **THEN** each item carries a category, a book index and a page, and that page
  renders from the shelf

#### Scenario: Nothing is invented
- **WHEN** the plan is asked for the same tune twice
- **THEN** the same items come back in the same order, because they are chosen
  from the shelf index by fixed rules and not by a model

### Requirement: The practice pane sits beside the tune in the main view

The practice surface SHALL be a pane of the chart view, shown beside the chart,
and SHALL NOT be a floating card over the chart or a strip inside the reference
panel. On a window wide enough for both, the chart and the practice pane SHALL
be visible at the same time, each at least 35% of the width.

#### Scenario: Side by side
- **WHEN** the practice pane is open on a wide window
- **THEN** the chart and the practice pane are both visible, and the practice
  pane is at least 35% of the sheet's width

#### Scenario: A drill runs inside the pane
- **WHEN** a drill starts while the practice pane is open
- **THEN** its controls render inside that pane, not in a fixed corner card

### Requirement: The plan comes from the tune that is open

The plan SHALL be derived from the open tune: its written key and the chord
qualities its changes actually contain, as read from the chart. Each item SHALL
state the reason it was chosen. A tune whose changes cannot be read SHALL still
get a plan, and the pane SHALL say the changes could not be read.

#### Scenario: The key picks the scale page
- **WHEN** a tune in F is open and the shelf holds a page labelled F major
- **THEN** that page is offered, and the reason names F as the tune's key

#### Scenario: Unreadable changes do not stop the plan
- **WHEN** the tune's changes cannot be read
- **THEN** the pane still lists tone and key pages, and says the changes were
  not read

### Requirement: The reference panel is for the picture

The reference panel SHALL hold the changes and the coach's visual, and SHALL NOT
inject a drill of its own.

#### Scenario: No drill in the panel
- **WHEN** a chart is opened
- **THEN** the reference panel contains no drill controls

### Requirement: A page drills itself

A chosen page SHALL be practicable from itself: its bars are read, the notes are
sounded, and a take is graded against the notes on that page. A page that cannot
be read SHALL say so plainly and SHALL NOT be drilled.

#### Scenario: Practise the page
- **WHEN** the player starts a page drill
- **THEN** the drill's targets are the notes read from that page

#### Scenario: An unreadable page refuses
- **WHEN** a page's notes cannot be read
- **THEN** the pane says the page cannot be read and offers no drill for it
