---
layout: default
title: "Synarmo: Local-First Auto-Suggest Engine"
description: "A local-first, low-latency auto-suggest engine for personalized next-word and short-phrase predictions across messaging, chat, and assistive typing workflows."
---

# Synarmo

<img src="https://raw.githubusercontent.com/vrraj/synarmo/main/assets/synarmo-app-icon.png" alt="Synarmo app icon" width="80" align="left" style="margin-right: 20px;">

**Synarmo** (*from synarmozo — "to join closely"*) is a local-first auto-suggest
engine tuned for fast next-word and short-phrase completions in messaging and
assistive typing.

<br>
<br>
<div style="display: flex; gap: 16px; flex-wrap: wrap;">
  <div style="flex: 1 1 200px; border: 1px solid #d1d5da; border-radius: 6px; padding: 12px 16px;">
    <span style="font-weight: 600; display: block; margin-bottom: 8px;">Flexible deployment</span>
    Embed in Python, run a local REST/WebSocket server, test directly in the browser <code>/ui</code>, or compose on iPhone with the native iOS app.
  </div>
  <div style="flex: 1 1 200px; border: 1px solid #d1d5da; border-radius: 6px; padding: 12px 16px;">
    <span style="font-weight: 600; display: block; margin-bottom: 8px;">Swappable local models</span>
    Run and benchmark quantized GGUF models locally via <code>llama.cpp</code>.
  </div>
  <div style="flex: 1 1 200px; border: 1px solid #d1d5da; border-radius: 6px; padding: 12px 16px;">
    <span style="font-weight: 600; display: block; margin-bottom: 8px;">Optional voice output</span>
    Speak composed messages aloud in one click via instant Browser TTS or OpenAI TTS.
  </div>
</div>

**Explore:** <a href="https://pypi.org/project/synarmo/" target="_blank" rel="noopener">PyPI</a> · <a href="https://github.com/vrraj/synarmo/tree/main/ios#readme" target="_blank" rel="noopener">iOS App</a>

<div style="border: 1px solid #d1d5da; border-radius: 6px; padding: 12px 16px;">
  <video src="assets/synarmo-auto-suggest.mp4"
         poster="https://raw.githubusercontent.com/vrraj/synarmo/main/assets/synarmo-context-aware-auto-suggest-voice.png"
         autoplay muted loop playsinline controls width="100%">
    <a href="assets/synarmo-auto-suggest.mp4">Watch the Synarmo auto-suggest demo</a>
  </video>
</div>

## Why This Exists

Real-time typing assistance breaks the moment it feels slow, generic, or
intrusive. Cloud LLMs are built for multi-paragraph chat over high-latency
network round-trips—not keystroke-level autocomplete on personal text.

**Synarmo** narrows the problem to fast, private next-word and short-phrase
prediction:

- **Warm Local Inference:** Loads the model once, keeps it resident in
  memory, and combines the active prefix with conversational context and
  personal profile memory to rank filtered, ready-to-insert (or spoken)
  continuations.
- **End-to-End Surfaces:** Exposes the same core engine across three
  interfaces:
  - a **Python SDK** for embedding into applications
  - an **iOS app** for on-device mobile typing and voice output
  - a **Web UI** for tuning ranking parameters, memory, and prompt
    behavior in real time
- **Speak Mode:** Reads newly appended text aloud—repeating until the
  message changes—via instant on-device Browser TTS or optional OpenAI
  TTS.
  > **Privacy note:** Local GGUF inference and Browser TTS keep the
  > composed text on the device. When OpenAI TTS is selected and an
  > `OPENAI_API_KEY` is used, Synarmo sends the supplied text to OpenAI's
  > speech API. That text is no longer solely local or private; use
  > OpenAI TTS only for content you are comfortable sending to OpenAI.

### Building & Testing Locally (Xcode)

You do not need a paid Apple Developer membership or an App Store listing to
run the app on your own device. Open the project in Xcode, sign in with a free
Apple ID (Personal Team), enable **Developer Mode** on your iPhone
(`Settings > Privacy & Security`), and run directly on a simulator or physical
iPhone. Note that free-account device installs expire every 7 days and require
rebuilding in Xcode.

## Primary use case: local type-ahead suggestions

Synarmo is designed for applications where another UI owns the typing
experience and needs suggestions from a reusable local engine.

```text
User typing -> App UI -> Python API or local service -> SynarmoEngine -> Suggestions
```

In practice:

```text
Current text + optional context + optional profile memory
-> PromptBuilder
-> ModelBackend
-> SuggestionRanker
-> 1 to 4 word suggestions
```

The core package stays UI-free. Applications can call it directly from Python
or talk to the local FastAPI service over REST or WebSocket.

## Architecture overview

Synarmo is split into two layers:

- **Synarmo Core**: inference, model lifecycle, context assembly, user memory,
  prompt construction, suggestion ranking, filtering, configuration, and
  service mode.
- **Applications**: desktop, browser, keyboard, mobile, web, or other UIs that
  call the core package or local service.

Runtime flow:

```text
User typing
  -> Application UI
  -> Python API or local WebSocket
  -> SynarmoEngine
  -> ContextAssembler + UserMemory
  -> PromptBuilder
  -> ModelBackend
  -> SuggestionRanker
  -> Suggestions
```

Current model backends:

- `llama-cpp`: local GGUF inference through `llama_cpp.Llama`

See [Architecture](ARCHITECTURE.html) for the full design notes and mobile
direction.

## What you get

- **Python prediction package** with `SynarmoEngine`, `predict()`, and
  `suggest()`
- **Local llama.cpp/GGUF backend** for real on-device inference
- **Context and profile memory hooks** for personalized suggestions
- **Suggestion ranking and filtering** tuned for short continuations
- **CLI commands** for one-off suggestions and an interactive compose loop
- **FastAPI service mode** for REST, WebSocket, and browser UI clients
- **Interactive `/ui`** for testing context, model behavior, and auto-suggest
  parameters
- **Voice-assisted compose UI** with a **Speak** button that voices the complete
  typed text through Browser TTS or optional OpenAI TTS

## Install

For real local inference with the service and browser UI support:

```bash
pip install "synarmo[llama,service]"
mkdir -p ~/models/synarmo
```

Create a `.env` file in the directory where you will run `synarmo` or your
Python app. This example assumes an Apple Silicon Mac with one integrated Metal
GPU:

```dotenv
LOCAL_MODELS_CACHE=~/models/synarmo
SYNARMO_MAX_SUGGESTIONS=3
SYNARMO_N_GPU_LAYERS=-1
SYNARMO_LLAMA_VERBOSE=0
SYNARMO_MODEL_REPO_ID=QuantFactory/Llama-3.2-1B-GGUF
SYNARMO_MODEL=Llama-3.2-1B.Q4_K_M.gguf
SYNARMO_MODEL_REVISION=4d1423f9c6e3ed6b48b20b9bf9fcf8dee4f16cdb
SYNARMO_MODEL_SHA256=ac81ee4bf5b82d94f380a87fd48560254b970107a94b6f228b2a36991853af60
```

When the `llama-cpp` backend starts, Synarmo checks `LOCAL_MODELS_CACHE` and
downloads `SYNARMO_MODEL` from `SYNARMO_MODEL_REPO_ID` at the pinned
`SYNARMO_MODEL_REVISION` if the GGUF file is missing, verifying the download
against `SYNARMO_MODEL_SHA256`. The first real request can take longer while
the model downloads and loads; later runs reuse the cached file.

## CPU/GPU support

Synarmo's `llama-cpp` backend can run on CPU-only systems or use GPU
acceleration when the installed `llama-cpp-python` runtime supports a backend
such as Apple Metal or NVIDIA CUDA.

The included `.env.example` configures runtime offload with:

```dotenv
SYNARMO_N_GPU_LAYERS=-1
```

Use `-1` to offload all possible model layers to the available GPU. Use `0`
for CPU inference or when debugging GPU issues. On this Apple M2 development
setup, the local `.env` uses:

```dotenv
SYNARMO_N_GPU_LAYERS=-1
```

`SYNARMO_N_GPU_LAYERS` is the number of model layers to offload, not the
number of GPUs. Apple M2 has one integrated Metal GPU; `-1` tells llama.cpp to
use it for all possible layers.

On the Apple M2 development setup with the default 1B Q4_K_M model and Metal
offload, local auto-suggest evaluation commonly shows prefill/prompt evaluation
around 50 tokens per second and short generation reaching around 95-100 tokens
per second on a lightly loaded machine. Real logs can vary when other apps are
active or when requests generate only a few tokens.

## Quick example

```python
from synarmo import SynarmoEngine

engine = SynarmoEngine.load(
    backend="llama-cpp",
    max_suggestions=3,
    max_suggestion_words=4,
    temperature=0.25,
    top_p=0.95,
    max_tokens=5,
)

suggestions = engine.suggest(
    text="My goals",
    context="in the gym working out with a coach. I am looking to build strength and being able to run up a flight of stairs without tiring",
)

print([item.text for item in suggestions])
```

The engine loads the model once and reuses it for later predictions when used
as an object or service.

## CLI and service

Run a single local suggestion request:

```bash
synarmo suggest "My goals" \
  --context "in the gym working out with a coach. I am looking to build strength and being able to run up a flight of stairs without tiring" \
  --backend llama-cpp
```

Start the local service:

```bash
synarmo serve --backend llama-cpp
```

Service mode keeps one model instance warm and exposes these notable endpoints:

| Endpoint | Use it for |
| --- | --- |
| `GET /health` | Check that the service is ready and see the active backend, model, and runtime diagnostics. |
| `POST /suggest` | Request suggestions from an app, script, keyboard, or other client. |
| `POST /evaluate/autocomplete` | Test auto-suggest parameters; this is the endpoint used by `/ui`. |
| `WebSocket /ws/suggest` | Keep a live suggestion channel open while a user types. |
| `GET /ui` | Open the browser interface backed by the same service. |

Minimal REST request:

```bash
curl -X POST http://127.0.0.1:8765/suggest \
  -H 'content-type: application/json' \
  -d '{"text":"My goals","context":"in the gym working out with a coach. I am looking to build strength and being able to run up a flight of stairs without tiring"}'
```

## Interactive UI

The source checkout includes a browser UI for testing local suggestions with
context and auto-suggest parameters. It uses the same `/health` and
`/evaluate/autocomplete` endpoints that client applications can call directly.

```bash
git clone https://github.com/vrraj/synarmo.git
cd synarmo
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[llama,service]"
cp .env.example .env
make model-ensure
make ux
```

Open:

```text
http://127.0.0.1:8765/ui
```

Stop the background service when finished:

```bash
make stop
```

## Summary

Synarmo is a reusable local suggestion layer for short, personalized
type-ahead. It is intentionally narrower than a general chatbot: it accepts
current text and context, keeps inference local when configured with a GGUF
model, and returns a few immediately insertable suggestions.

The Python implementation is also the reference shape for future applications,
including desktop clients, browser integrations, keyboards, and mobile apps
that use the same prompt, memory, ranking, and service contracts.

## Documentation & Links

### Packages

* [GitHub Repository](https://github.com/vrraj/synarmo)
* [PyPI Package](https://pypi.org/project/synarmo/)

### Documentation

* [Full README](https://github.com/vrraj/synarmo#readme)
* [API Reference](api-reference.html)
* [Usage Guide](usage-guide.html)
* [Deployment Guide](DEPLOYMENT.html)
* [Architecture](ARCHITECTURE.html)
* [iOS App](https://github.com/vrraj/synarmo/tree/main/ios#readme)
