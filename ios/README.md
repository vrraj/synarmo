# Synarmo for iOS

This directory contains a standalone native iOS application. It is deliberately
separate from the Python package: `pyproject.toml`, `src/`, the FastAPI
service, and the desktop browser UI neither build nor import this code.

## First device-performance milestone

The initial target is `Llama-3.2-1B.Q4_K_M.gguf`. The app downloads the model
after installation rather than bundling it inside the app, caches it under
`Application Support`, loads it through `llama.cpp`, and records model load
and suggestion latency so you can measure real-device responsiveness before
expanding features.

## Open and run

1. Install full Xcode (Command Line Tools alone cannot build an iOS app).
2. Open `Synarmo.xcodeproj` and choose a signing team (a free Apple ID
   personal team works for local testing without an App Store listing).
3. Select an iPhone simulator to exercise the UI, or a physical iPhone (with
   **Developer Mode** enabled in `Settings > Privacy & Security`) to test
   model inference and `AVSpeechSynthesizer` output. Free-account device
   installs expire after 7 days and require rebuilding in Xcode.
4. Add the `llama.cpp` XCFramework per `Docs/llama-cpp-integration.md` and set
   `SYNARMO_LLAMA_CPP=1` for the app target. Until linked and enabled, the app
   reports that on-device inference is unavailable rather than returning fake
   model output.

The default model URL is pinned to Hugging Face revision
`4d1423f9c6e3ed6b48b20b9bf9fcf8dee4f16cdb`. Before use, the app checks the
downloaded GGUF against SHA-256
`ac81ee4bf5b82d94f380a87fd48560254b970107a94b6f228b2a36991853af60` and its
expected byte size. Redistributors remain responsible for confirming
distribution rights for the model artifact.

## What is persisted

- **Compose & speech settings:** `UserDefaults`
- **Named context presets & active preset:** `UserDefaults`
- **Downloaded GGUF model:** `Library/Application Support/Synarmo/Models/`
  (excluded from device backups since it can be re-downloaded)

Typed text and generated suggestions are never sent to a remote server by
this app.

## Context presets

Use **Settings → Context Presets** to save named scenarios (such as a
doctor's office visit). Selecting a preset copies it into the editable
working context used for suggestions; editing that working context does not
alter the saved preset unless you explicitly save a new one or update the
active preset. The Compose screen also provides a quick context picker when
presets are saved.
