# Verification

## What was proved

### Where the delay was
A 4.0 s spoken phrase was synthesised once with the app's own key and replayed,
as raw 24 kHz PCM, into a real WebRTC session minted by `/api/realtime/session`,
exactly as the page does it. Against that session:

| transcription model | commit -> transcript | transcript |
|---|---|---|
| `whisper-1` | **1997 ms** | `in Blue Bossa.` (start of the sentence lost) |
| `gpt-4o-mini-transcribe` | **1403 ms** | `Coach, what should I practice first?` |

A typed turn measured a first delta of 334-388 ms with the full session (63
tools, 13 692 chars of instructions) and 245-269 ms with a one-sentence prompt
and no tools, so the ~12 330-token payload costs about 90 ms and is not what
made the coach feel slow.

### The fix, measured
With the new session body and the page's commit-time answer, a paced 4 s phrase
produced `input_audio_buffer.committed` then `output_audio_buffer.started`
**360 ms** later, and a complete spoken reply (`"Let's jump back into our lesson.
We're working on \"Yes or No\" by Wayne Shorter ..."`) about 4 s after the turn
ended - the length of the sentence itself. Before the change the same turn spent
1.4-2.2 s in silence first.

### The detector
`silence_duration_ms` 300 split the phrase at its first comma into two turns
(`Coach`, then `What should I practice first?`). 400 and 500 both kept one turn,
so 400 is kept. `prefix_padding_ms` went 300 -> 200.

### The suite
`test_app.py`: **ALL PASS**, 0 FAIL, 63 coach tools, with six new checks covering
the session body and the page's commit-time behaviour.

## What was NOT proved
- **A real microphone into the real page.** Every timing above came from the same
  WebRTC session, the same mint endpoint and the same audio format, injected from
  a synthesised phrase rather than captured from the player's microphone. The
  page's own listening path (getUserMedia, `replaceTrack`, the tap-to-stop release)
  was not exercised in this build.
- **A spoken reply that does not call a tool.** The probe asked "what should I
  practice first", which the coach answers with a tool call (`read_screen`), and a
  probe has no tool host. The 360 ms figure is commit -> audio for the turn that
  did speak; a turn that calls a tool adds the app's own tool time on top, which
  is unchanged by this work.
- **Long-tone or noise discrimination.** A sustained note longer than 600 ms can
  now be treated as a turn while the dock is listening, where the old transcript
  gate would usually have ignored it. The dock says "Listening - tap to stop", so
  listening means talking to the coach, but this is a behaviour change and it was
  not rehearsed with a horn.
- **`gpt-4o-transcribe`.** The third model was tried and its probe never
  completed, so it was not used.
