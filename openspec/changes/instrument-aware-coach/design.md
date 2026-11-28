# Design

Store each instrument's level and next practice step in an app-owned JSON file under the existing data root. Use atomic replacement and serialize writes. Persist the active instrument in the same service so desktop origin changes preserve selection. Chart edition and sounding transposition remain distinct from the musician's actual instrument. Scope this to the current local installation.

The Coach hub can start a lesson, change instruments and resume a saved step. Its text-triggered turn and push-to-talk share one Realtime session and the same app tool dispatch. Include the instrument and checkpoint in screen state. Use app data and library search to ground teaching. Use the existing practice tools and recorded-take feedback for performance evidence. Saved progress requires an explicit learner decision or confirmation. Keep the hub usable when the voice service or microphone is unavailable.

Verify the public storage API and its durable artifact, then use the application UI to check setup and resumption. Voice, code tools and mic performance require separate acceptance in the real runtime.

During a drill recording, reuse the app's local pitch detector to show detected written pitch and credit matching explicitly timed targets. Keep provisional measurements distinct from the finished transcription and audio judge. Persist a bounded summary under the existing take ID with the captured audio and expose it through drill status and take results. Capture begins through the existing Start action and ends on completion or Stop. Keep voice conversation separate from instrument capture.
