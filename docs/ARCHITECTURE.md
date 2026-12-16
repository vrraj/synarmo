# Synarmo Architecture

> **New to Synarmo?** Start with the [overview](index.md) or the [usage guide](usage-guide.md).

## Product Vision

Synarmo is an AI communication companion that learns a user's communication
style, personality, long-term preferences, current conversation, context, and
intent. It uses local inference to provide low-latency personalized suggestions
for people who type to communicate.

## Two Layers

### Synarmo Core

The pip package contains the reusable suggestion engine and a separate,
UI-free voice-output module:

- local LLM inference
- model loading and lifecycle
- context management
- profile and memory management
- prompt construction
- suggestion generation
- ranking and filtering
- configuration
- `synarmo.speak()` and `synarmo.voice.VoiceService` for Browser or OpenAI
  speech output

The public API should remain small:

```python
import synarmo
from synarmo import SynarmoEngine

engine = SynarmoEngine.load(profile="user", backend="llama-cpp")
engine.suggest(text=current_text, context=current_context)

voice_result = synarmo.speak(current_text, output="browser")
```

### Synarmo Applications

Applications contain only UI and integration code:

- desktop app
- web app
- local website
- communication app
- keyboard integration
- browser extension
- mobile app

Applications talk to Synarmo Core through the Python API or local service.

## Runtime Flow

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

User presses Speak
  -> Application UI
  -> synarmo.speak() or POST /voice
  -> VoiceService
  -> Browser instruction or OpenAI WAV audio
```

## Model Backends

Backends implement a small protocol:

```python
class ModelBackend(Protocol):
    def generate(self, prompt: str, options: GenerationOptions) -> str: ...
```

Runtime backend:

- `llama-cpp`: GGUF backend through `llama_cpp.Llama`, with CPU or supported
  GPU offload controlled by `SYNARMO_N_GPU_LAYERS`
- `mock`: deterministic verification backend for API, service, UI, and CI wiring checks

Future backends:

- Core ML for iPhone
- MLX for Apple Silicon experiments
- remote backend for evaluation only

## Technology Components

### Backend

| Component | Role |
| --- | --- |
| `SynarmoEngine` | Main engine API for loading models and generating suggestions |
| `ModelBackend` | Protocol for pluggable inference backends |
| `LlamaCppBackend` | GGUF model inference via llama-cpp-python |
| `MockBackend` | Deterministic verification backend for API, service, UI, and CI wiring checks |
| `ContextAssembler` | Builds conversation context from user memory |
| `UserMemory` | Manages user profiles, preferences, and conversation history |
| `PromptBuilder` | Constructs prompts for the model |
| `SuggestionRanker` | Ranks and filters generated suggestions |
| `SynarmoConfig` | Configuration management with environment variable support |
| `VoiceService` | Standalone Browser/OpenAI text-to-speech adapter; independent of suggestion-model lifecycle |
| `VoiceOutput` | Normalized text plus optional WAV payload returned by voice output |

| Infrastructure Component | Role |
| --- | --- |
| llama-cpp-python | Local GGUF model inference runtime, including CPU, Metal, CUDA, or other supported native backends |
| huggingface-hub | Model downloading and caching for configured Hugging Face repos |
| Core ML | Future iOS model runtime option |
| MLX | Future Apple Silicon experiment runtime option |

### Runtime Configuration

| Setting | Role |
| --- | --- |
| `SYNARMO_MODEL_REPO_ID` | Hugging Face repo used for automatic GGUF download |
| `SYNARMO_MODEL` | GGUF filename in the repo/cache, or a local model path |
| `LOCAL_MODELS_CACHE` | Local model cache directory |
| `SYNARMO_N_GPU_LAYERS` | Number of model layers to offload; `0` is CPU-only, `-1` asks llama.cpp to offload all possible layers |
| `SYNARMO_LLAMA_VERBOSE` | Enables native llama.cpp load/performance logs, including prefill and generation tokens/sec |
| `SYNARMO_VOICE_BACKEND` | Default voice output: `browser` or `openai` |
| `SYNARMO_OPENAI_TTS_MODEL` | OpenAI speech model used when `openai` is selected |
| `SYNARMO_OPENAI_TTS_VOICE` | OpenAI voice used when `openai` is selected |
| `SYNARMO_OPENAI_TTS_INSTRUCTIONS` | Optional OpenAI speech delivery instructions |
| `OPENAI_API_KEY` | Server-side credential required only for OpenAI output; never sent to browser JavaScript |

### Service Layer

| Component | Role |
| --- | --- |
| FastAPI app | Local REST, WebSocket, and UI service |
| Pydantic request/response models | Validate API payloads and shape responses |
| Jinja2 templates | Render the browser UI |
| Static file serving | Serve UI CSS and JavaScript |
| Uvicorn | ASGI server used by `synarmo serve` |

| Endpoint | Role |
| --- | --- |
| `GET /health` | Service health and model status |
| `POST /suggest` | Generate suggestions over REST |
| `POST /evaluate/autocomplete` | Evaluate auto-suggest candidates |
| `POST /voice` | Return Browser speech instructions or OpenAI WAV output for full typed text |
| `WebSocket /ws/suggest` | Real-time suggestion channel |
| `GET /ui` | Browser-based UI |
| `GET /docs` | FastAPI-generated API documentation |

### Frontend

| Component | Role |
| --- | --- |
| HTML templates | Browser UI structure rendered by Jinja2 |
| CSS assets | Local UI styling |
| JavaScript assets | Browser-side API calls, parameter controls, and rendering |
| `/ui` page | Interface for testing context and auto-suggest parameters |

### Interfaces

| Interface | Role |
| --- | --- |
| Python API | Embed suggestions in Python applications |
| `synarmo.speak()` | Create Browser speech instructions or OpenAI WAV output from complete text |
| Service mode | Run Synarmo as a local server for REST, WebSocket, and browser UI clients |
| CLI | Run one-off suggestions, compose loop, or local service |
| Configuration | `.env`, profile settings, and runtime configuration updates |

**Python API**
```python
from synarmo import SynarmoEngine

engine = SynarmoEngine.load(backend="llama-cpp")
suggestions = engine.suggest("I want to", context="At home")
```

Voice output is intentionally separate from suggestion inference:

```python
import synarmo

result = synarmo.speak("I want to call my family.", output="browser")
```

Browser output is spoken by the client device; OpenAI output is generated on
the server and returns WAV bytes. Synarmo does not load a local TTS model. The
separate `synarmo-echo` repository is the future evaluation area for standalone
voice providers and an MCP adapter.

## Performance Principles

- Load the model once and keep it warm.
- Use `SYNARMO_N_GPU_LAYERS=-1` when the installed llama.cpp runtime supports
  Metal/CUDA GPU offload; use `0` for portable CPU-only operation.
- Use `SYNARMO_LLAMA_VERBOSE=1` temporarily to inspect native llama.cpp
  throughput, KV cache, and buffer diagnostics.
- Keep the prompt short and purpose-built.
- Return a small set of short phrase continuations; the default is three.
- Prefer WebSocket for live typing.
- Keep ranking cheap and deterministic.
- Separate latency-sensitive suggestion logic from admin/config APIs.
- Keep voice output separate from the warm local suggestion model so Browser
  speech has no model cost and OpenAI speech is loaded only on demand.

## iPhone Plan

The iPhone app should not embed this Python package directly. Instead, it should
reuse the same architecture:

- Swift model backend using Core ML, llama.cpp mobile, or MLX where appropriate
- Swift equivalents of memory, context assembly, prompt building, and ranking
- same request/response schema as the local service
- export/import user profiles so desktop training and mobile use can share data
- use `AVSpeechSynthesizer` for native on-device iPhone speech rather than a
  Python TTS runtime

The Python package remains the reference implementation and evaluation harness.
