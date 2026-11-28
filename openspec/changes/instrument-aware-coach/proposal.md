# Proposal

## Why

RealBook has a voice coach and a practice curriculum. Learners need a first lesson for their instrument and a way to resume it after reopening the app.

## What Changes

- Add instrument selection, a saved lesson checkpoint and an obvious start or resume action.
- Give the Realtime coach the saved context and connect lesson actions to the existing scales, charts, practice shelf and recorded-take tools.
- Provide a text-triggered lesson turn alongside push-to-talk.

## Capabilities

### New Capabilities

- `instrument-aware-coach` adds local instrument-specific lesson continuity and Realtime lesson controls.

### Modified Capabilities

## Impact

FastAPI, the Coach tab, the voice tool catalog and the existing OpenAI Realtime session.

## Live drill feedback

Show detected pitch and matching targets during a deliberately started drill. Save measured feedback with the same attempt's audio for later coaching.
