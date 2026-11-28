# Verification report — change `ear-and-map`

## 1. Platform

macOS on Apple silicon, `/opt/homebrew/bin/python3`, the live launch agent
`com.jjohnson.realbook` on port 8900.

## 2. Honest note on order

The two features were built before this change document was written; this file
records them afterwards rather than claiming the spec came first. The standing
rule (validate before code) was met for every earlier change in this repo and was
missed here.

## 3. What was proved

| Proof | Result |
|---|---|
| `gpt-audio` accepts a WAV over `/v1/chat/completions` | HTTP 200, `total_tokens 124`, JSON reply |
| The route on a real take | 200, `gpt-audio-2025-08-28`, 2.04–2.51 s, `confidence: high` |
| The verdict's content | notes heard, range F4–D5, tempo, tone, a fix, bars |
| No take | 404 with a plain sentence |
| The coach tool | 58 tools, page and server agree |
| `test_app.py` | ALL PASS, 0 FAIL |
| Browser 1280×800 map | 7 groups, 21 items, Escape closes, `errs: []` |
| Browser 402×874 ear | verdict rendered, `errs: []` |

## 4. What was NOT verified

- **Pitch accuracy of the ear on a real saxophone is unmeasured.** On synthesised
  sine tones it reported the right shape and note count but named the pitch set a
  whole tone off; on the real take it reported range F4–D5 and a plausible
  description, but that take's true pitches were not independently checked.
- Two judgments of the same take disagreed on tempo ("rushing" then "dragging") —
  the ear is an opinion, not a measurement, and the UI says "confidence".
- No judgment was driven by live voice; `judge_take` was exercised through the
  route and the page, not through a spoken round trip.
