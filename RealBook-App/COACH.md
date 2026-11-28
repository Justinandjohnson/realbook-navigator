# RealBook Navigator and the live jazz coach

## How the app fits together

| Surface | What the player can do | Where it lives |
| --- | --- | --- |
| Find a tune and Jam essentials | Search indexed Real Book editions, browse standards, open scanned charts, view changes and download original pages | `server.py`, `static/index.html`, `jam_essentials.json`, and the local book indexes |
| Chart workspace | View a chord grid and reference pane, annotate a page, attach a recording, adjust speed, loop bars and map playback to the printed page | `static/index.html`, `/api/grid`, `/api/changes`, `/api/audio` |
| Band and chart editing | Generate a backing band, change style or key, edit and import charts, and export formats such as MIDI, MusicXML and iReal Pro | `band/`, `songbook/`, `chartexport/`, `static/band-render.js` |
| Coach and practice materials | Browse scales and modes, the five-level curriculum, exercises and composer guides. Open key drills and song plans in the chart workspace | `coach/`, `/api/plan`, `/api/songplan`, `/api/exercise`, local practice shelves |
| Tools | Keep time with the metronome, check pitch with the tuner, and track tunes in the practice log | Browser audio and IndexedDB |
| Recording tools | Record a solo, see its notes over the chart, review detected chords from audio and separate stems for focused listening | `solo/`, `listen/`, `isolate/`, `audition.py` |
| Desktop app | Launch the same local FastAPI server as a sidecar and open the same frontend in a Tauri window. Data and optional imported books live separately from the executable | `src-tauri/`, `server.py`, `importer.py` |

Scanned scores, machine-read chord grids, scanned exercise notation and the searchable text index have different coverage. A failed lookup can mean a page or source was never indexed. Machine-read harmony and bar grids come from the E♭ edition. An exact question about printed bars requires evidence from the selected edition and page. IndexedDB holds practice logs, annotations and bar maps for the browser origin. The data root holds installed books, app-owned state and, in the desktop build, recordings and caches.

## How voice works today

- The dock requests a short-lived Realtime credential from FastAPI. Browser WebRTC sends push-to-talk speech to OpenAI and receives spoken replies. The Start/Resume and page-brief buttons send text on the same Realtime connection without requesting microphone access. The OpenAI API key stays on the server.
- The dock uses the speech transcript to decide whether to request a response. The turn endpoint can consult the configured OpenRouter model before the browser requests a reply. The client groups tool results from the same response and deduplicates calls by ID. The voice tool menu comes from `tools/catalog.py`, and browser `Coach.act` dispatches calls to app controls.
- The coach can inspect the screen, find charts, look up scales, search the indexed books, read a source page, open that material, and work with the metronome, tuner, loops, recordings, band and practice log. Its search is grounded in imported local materials. External playalong links open a search for the player.
- The tuner measures pitch from the local mic. Drill and solo capture use separate recording paths. For recorded feedback, `judge_take` can send audio and musical context to the OpenAI audio judge. A voice reply alone does not establish that the app heard the player perform.
- Before this change, the learning path displayed the same five-level list to everyone. The selected chart edition could survive a reload, but there was no saved learner checkpoint. The voice instructions assumed an alto sax player, and a chart edition such as B♭ could not distinguish trumpet from tenor sax or clarinet.

## Instrument-aware lesson flow

1. Open **Coach**, pick your actual instrument and choose your level.
2. Start a lesson or resume your saved step. The coach can inspect that context through its app tools and give you one exercise to try. You can also hold to talk.
3. For a scale or tune, the coach can fetch the material and open the relevant screen. For a question about the practice books, it can search the index, read the actual page and show the source.
4. Use a click, tuner, drill or recorded take as appropriate. Save the next step yourself or ask the coach to save it. The local data root keeps a separate checkpoint for each instrument. The scope is one local installation. Voice requires an OpenAI key configured on the app server. The app can still save progress and open the practice shelf when voice is unavailable.

Actual instrument, preferred chart edition, written pitch and sounding pitch are separate concepts. General lessons can use the saved instrument now. The existing sax fingering reference and detailed written-note conversion have more limited coverage. The coach should identify those limits instead of extrapolating a sax fingering or transposition to another instrument.

## Feedback while you play

Start a guided drill when you are ready to play. The recorder and live pitch detector use the same microphone stream. When the detector has a clear note, the drill shows the written pitch for the selected instrument. If a confidently detected note matches an explicit target near its scheduled beat, the drill marks that match while you play. It preserves uncertainty for targets it cannot confirm.

Each completed attempt saves the recording and any live target observations under one take ID. After the take, Basic Pitch transcribes it and the drill can display the recorded-audio verdict. The audio player lets you hear the same saved take. The coach can refer to that take again after a reload and keep the live pitch measurements, transcription and audio verdict distinct. Conversational push-to-talk is a separate input.

## Reusing solo analysis for lessons

Solo analysis has three inputs that a coached exercise can reuse.

| Input | Current use | Lesson application |
| --- | --- | --- |
| Transcribed note events | Show notes and timing over the selected chart | Compare a played scale or arpeggio against a supplied target, with explicit pitch convention, missed notes and likely extra detections |
| Tempo, bars and chart | Align a solo to the backing track and show how notes fit the harmony | Check beat placement, continuity through a section, or guide-tone landing points in a ii–V–I |
| Recorded waveform | Ask the audio judge about the take | Discuss tone, articulation and phrasing, with confidence and a specific listening example where available |

The existing drill runner already records each attempt through the solo transcription pipeline, grades supported targets, and asks the audio judge for feedback on the same take. The coach can use that path for an appropriate exercise, then name one thing to repeat and save it as the next step. For a later dedicated exercise mode, the lesson should pass the expected notes or rhythm, exact instrument and pitch convention, tempo and take ID into the analysis. This would make the quantitative result traceable to the intended exercise. Lower-register instruments, polyphonic instruments, accompaniment bleed and continuous live correction need their own acceptance evidence.

The supplied calibration command selected take `1fa2e7a5a8614a26`, tagged C instrument and *Autumn in New York*. Its WAV matches the generated `eval/solo_test_signal.py` fixture byte for byte. The comparison to the supplied C-major scale is invalid as a real sax measurement. To measure real performance, record the written ascending and descending scale, verify the recording instrument and heard audio, and use the resulting take ID with `--take`. The evaluator reports matched-note pitch separately from recall and precision.

## Implementation and verification

The [OpenSpec proposal](../openspec/changes/instrument-aware-coach/proposal.md), [design](../openspec/changes/instrument-aware-coach/design.md), and [tasks](../openspec/changes/instrument-aware-coach/tasks.md) define the first release. Storage, browser flow, model responses and real performance are distinct checks. The local API can prove durable progress. A fresh Realtime lesson and actual instrument capture establish what the model and microphone can do in use.

### Acceptance results

Three fresh `gpt-realtime` scenarios ran through the Chrome extension relay. Flute first start and alto sax resume passed. The alto lesson opened the written G-major scale and carried over the saved 72 BPM step. The piano lesson opened the correct printed *Blue Bossa* chart and offered a usable roots exercise. It still implied it had verified the printed bars and omitted the full four-bar root sequence, so that scenario is partial.

The public API integration checks verified a fresh process can load the saved instrument and checkpoints, including instruments that use the same chart edition. A recorded chart-data replay resolved the concert *Blue Bossa* chart from PDF page 64 to the matching E♭ harmony source on PDF page 56 and rejected the colliding record for *Body and Soul*. The full app suite passed. The live checks observed streamed transcripts and app actions. Real microphone capture and speaker playback remain unverified.
