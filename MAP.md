# Where everything is

The app answers this itself: open a chart and press **🗺** in the header, or
press **?** anywhere. That screen reads `GET /api/map`, so the directory below
and the one on screen are the same list — update `server.py`'s `api_map` and both
change together.

## Find a tune
| What | Where | Behind it |
|---|---|---|
| Search the books | search box at the top (`#q`), or press `/` | `GET /api/search` |
| Change instrument (C, Bb, Eb, F, Bass clef) | the instrument pills under the search box | `GET /api/index` |

## Read the page
| What | Where | Behind it |
|---|---|---|
| Open a chart | click a search result | — |
| Chord grid | **▦** in the chart header (opens on the right) | `GET /api/grid/{book}/{page}` |
| Reference panel (fingering, scale, coach notes) | **🎼** in the chart header | `GET /api/changes/{book}/{page}` |
| Highlight bars, add notes | drag on the scanned page | — |

## Practise
| What | Where |
|---|---|
| Play the tune / the band | the transport under the chart |
| Loop a region | the loop control beside the transport |
| Metronome and tuner | **⏱** and **🎯** in the header |
| Drills and lessons | **🥁**, or ask the coach |
| Scale drill for the tune's key | the **🎼** reference panel |

## Record and hear it back
| What | Where | Behind it |
|---|---|---|
| Record your solo | **🎤** in the chart header | `POST /api/solo/start` |
| Hear the take, judged | in *Your solo*, press **"Hear this take and judge it"** | `POST /api/audition/judge` |

The judge sends the **recording itself** to an audio model (`gpt-audio`) with the
tune, key, tempo and changes, so the verdict is about how it *sounded* — time,
tone, phrasing, where the line sat on the changes — not just which notes a
transcriber guessed. The verdict is stored on the take, and the coach calls the
same route through its `judge_take` tool, so "how did that take sound?" works by
voice too.

## Work with audio
| What | Where | Behind it |
|---|---|---|
| Separate the instruments | **🎚** | `POST /api/isolate/start` |
| Recognise the changes from a recording | **🎧** | `POST /api/listen/start` |
| Send a recognised take to the editor | *Open in the editor* in the listen pane | — |

## Edit and export
| What | Where | Behind it |
|---|---|---|
| Edit the chart | **✎** in the chart header | `POST /api/chart/edit` |
| Export one player's part (MIDI) | Editor → *Your part* → **Export my part (MIDI)** | `POST /api/chart/export/midi` |
| Export iReal Pro, MusicXML, setlist, PDF, band audio | Editor → *Export* | `POST /api/chart/export/{fmt}` |

## Ask the coach
| What | Where |
|---|---|
| Talk (push to talk) | the *Hold to talk* dock at the bottom |
| Judge a recorded take by voice | ask "how did that take sound?" |

## Where the code lives
| Path | What |
|---|---|
| `RealBook-App/server.py` | FastAPI app: every route, the 58 coach tools, `api_map` |
| `RealBook-App/static/index.html` | the whole no-build UI (panes, coach, player, editor) |
| `RealBook-App/chartexport/` | chart model, edits, theory, MIDI, MusicXML, iReal Pro |
| `RealBook-App/band/` | arrangement, chord parsing, styles, MIDI |
| `RealBook-App/solo/` | Basic Pitch transcription |
| `RealBook-App/isolate/` | HT-Demucs stem separation |
| `RealBook-App/listen/` | chord recognition |
| `RealBook-App/audition.py` | the ear: judges a recording with `gpt-audio` |
| `Library/harmony_ai/` | machine-read chords per book (data) |
| `Library/grid_ai/` | cached bar grids per book (data) |
| `openspec/changes/` | one folder per capability, each with tasks and verification |
| `RealBook-App/src-tauri/scripts/release.sh` | the one local release method |
