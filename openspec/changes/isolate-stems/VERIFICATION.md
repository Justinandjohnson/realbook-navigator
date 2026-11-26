# Verification report — change `isolate-stems`

## 1. Platform

- macOS on Apple silicon, `aarch64-apple-darwin`. Python is `/opt/homebrew/bin/python3`. Nothing here was run on Windows or Linux.
- Inference is `onnxruntime` + `numpy` only — **no PyTorch, no TensorFlow**. The live app is the LaunchAgent `com.jjohnson.realbook` on port **8900** with `REALBOOK_HOME=/Users/jjohnson/Jazz`; server-side proofs ran against a spare instance on port 8966 stopped by PID (never `pkill -f server.py`).

## 2. What the change is

Isolating one instrument out of a recording, cleaning it up, and turning it into notation. The model is **HT-Demucs 6-stem** (`htdemucs_6s`) exported to ONNX by StemSplit — **MIT** (the card: "This repo is MIT-licensed, matching the original HT-Demucs"; architecture and weights are Meta AI's MIT `facebookresearch/demucs`). It runs on onnxruntime + numpy with no PyTorch, so it adds a weight file (136,428,532 bytes, fetched once by `fetch-models.sh` and bundled at build time), not a runtime. The six stems are `drums bass other vocals guitar piano`. A lead horn lands in **`other`** (measured), which is what "The horn" means in the UI — there is **no saxophone stem** — and the enhancement's harmonic mask then narrows `other` further toward the line, for free. The cleaned stem is handed to the **existing** solo transcriber, so notation, MusicXML, MIDI and the in-place editor all come for free.

## 3. What was proved, and how

| Proof | Result |
|---|---|
| `openspec validate isolate-stems --strict` | **valid**, printed before any `isolate/` file existed |
| the model really runs without PyTorch | input `('mix', [1, 2, 343980], 'tensor(float)')`, output `('stems', [1, 6, 2, 343980], 'tensor(float)')`; **2.76 s** for one 7.8 s segment bare, **~8.6 s** including session init |
| routing, by correlation against known sources | **bass → `bass` +0.99**, **drums → `drums` +0.98**, **horn → `other` +0.79**, synth chord → `other` +0.62 |
| the enhancement (and its defect) | the first hard gate destroyed a sustained tone (RMS 0.1066 → 0.0076, 57 % gated); after the Wiener fix 0.1066 → **0.0487** (−6.8 dB), 19 % gated, the tone survives |
| routes over real HTTP (spare port 8966) | **`ISOLATE ROUTE PROOF: ALL PASS`**, 20 checks — parts (six stems, `horn: "other"`, MIT model); a `{stem:"horn", enhance:true}` job → `done`, `stem=other`, six `levels`, three `steps`, the no-saxophone-stem note; the part served `352,844 b` `RIFF/WAVE` 1 ch / 2 B / 44 100 Hz, **rms 0.0193**; every refusal right |
| adversarial (in-process `TestClient`) | `eval/isolate_adversarial.py` → **`ADVERSARIAL PASS`**, 27 checks, including the mistaken-reading guard (`vocals` came back `51.5 dB below "bass"` and said so) and two concurrent separations both finishing |
| the pane, in a browser | **402×874** and **1280×800**, **`errs: []` at both**: a real separation through the pane; the **Transcribe this** hand-off drives the existing solo pane and the vendored OSMD draws the notation; on the desktop the pane opens 563 px beside the chart |
| the suite and every change | `test_app.py` → **`ALL PASS`**, 0 FAIL, with a new isolate block; every change under `openspec/changes/` valid under `--strict` |

**One real defect was found by driving the feature rather than reading it:** "Transcribe this" always failed with `The transcriber failed: the take must be 22 050 Hz mono`, because the separator writes 44 100 Hz (often stereo) and the transcriber demands 22 050 Hz mono. Fixed by reusing the solo recorder's own resampler (`window.Solo._takeAsWav`) — one resampler in the app.

## 4. What was NOT verified

- **No real recording was ever measured.** Every take is synthesised — a six-harmonic saw "horn", a bass sine, a piano-ish chord and noise-burst drums. The 0.79 horn→`other` correlation, the enhancement numbers and the browser pass are all on synthesised audio. **Separation quality on a real jazz mix is UNMEASURED**, and the 0.79 figure must be quoted as a synthesised-mix number.
- **There is no saxophone stem.** A horn lands in `other`, which also holds piano/guitar bleed; the harmonic mask narrows it but this is a lead-line aid, not a surgical split. A trained sax stem would be a separate ML project (labelled data, GPU fine-tuning, a training-data licence check) and is deliberately not part of this change.
- **A drum-only take was not separately exercised** as an input (a silent stem and a corrupt body were; the drum-only case in the task list is unproven).
- **The packaged proof is now DONE** (task 3.4): the 0.7.0 application was built and `/Applications/RealBook Navigator.app/Contents/MacOS/realbook-server`, run with `env -i PATH=/usr/bin:/bin`, served `/api/isolate/parts` (six stems, `horn: "other"`, MIT model) and a real `{stem:"horn"}` separation (`state=done`, `stem=other`, six levels, enhancement steps), and served the part with byte ranges (**`PACKAGED SMOKE: ALL PASS`**). What remains unproved is accuracy, not presence: the take was synthesised, so separation quality on a real mix is still unmeasured.
- **Only one browser viewport pair was driven** (402×874 and 1280×800 in Chromium), not other browsers, and not the packaged Tauri window.
- **A long recording was not timed** — the segments measured are 7.8 s; a multi-minute file chunks through the same overlap-add but its total runtime was not measured.
- **The mistaken-reading guard is a threshold, not a proof**: 6 dB below the loudest other stem is where it speaks, chosen by hand.

## 5. How to run the checks yourself

```sh
export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:REALBOOK_HOME" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)

cd /Users/jjohnson/Jazz/RealBook-App && /opt/homebrew/bin/python3 test_app.py
cd /Users/jjohnson/Jazz/RealBook-App && REALBOOK_HOME=/Users/jjohnson/Jazz /opt/homebrew/bin/python3 eval/isolate_adversarial.py
cd /Users/jjohnson/Jazz && openspec validate isolate-stems --strict
```

The isolation model is fetched by `RealBook-App/src-tauri/scripts/fetch-models.sh` into the gitignored `RealBook-App/isolate/models/`; nothing is downloaded at runtime. The three exported values are live secrets: export them into the process, never print them, never copy one into a file, a commit or a message.
