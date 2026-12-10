from pathlib import Path
from time import perf_counter

from synarmo.config import AutocompleteStrategy, VoiceBackendName
from synarmo.contexts import ContextPresetStore
from synarmo.engine import SynarmoEngine
from synarmo.voice import VoiceService


_UI_ROOT = Path(__file__).resolve().parent.parent / "ui"
_UI_TEMPLATES_DIR = _UI_ROOT / "templates"
_UI_STATIC_DIR = _UI_ROOT / "static"


def create_app(engine: SynarmoEngine, *, contexts_path: Path | None = None):
    try:
        from fastapi import FastAPI, HTTPException, Request, WebSocket
        from fastapi.responses import HTMLResponse, RedirectResponse, Response
        from fastapi.staticfiles import StaticFiles
        from fastapi.templating import Jinja2Templates
        from pydantic import BaseModel
    except ImportError as exc:
        raise RuntimeError("Install service extras first: pip install synarmo[service]") from exc

    compose_defaults = _compose_defaults(engine)
    voice = VoiceService()
    context_store = ContextPresetStore(contexts_path or Path.cwd() / "contexts.yaml")

    class SuggestRequest(BaseModel):
        text: str
        context: str | None = None

    class SuggestResponse(BaseModel):
        suggestions: list[str]
        scores: list[float]

    class VoiceRequest(BaseModel):
        text: str
        backend: VoiceBackendName | None = None

    class ContextPresetRequest(BaseModel):
        name: str
        text: str

    class AutocompleteEvalRequest(BaseModel):
        text: str
        contexts: list[str]
        choices: int = compose_defaults["choices"]
        candidate_tokens: int = compose_defaults["candidate_tokens"]
        candidate_words: int = compose_defaults["candidate_words"]
        temperature: float = compose_defaults["temperature"]
        top_p: float = compose_defaults["top_p"]
        logprob_pool: int = compose_defaults["logprob_pool"]
        strategy: AutocompleteStrategy = compose_defaults["strategy"]

    class AutocompleteCandidateResponse(BaseModel):
        text: str
        starter: str
        rest: str
        logprob: float

    class LogprobTokenResponse(BaseModel):
        text: str
        logprob: float

    class AutocompleteEvalItemResponse(BaseModel):
        context: str
        prompt: str
        candidates: list[AutocompleteCandidateResponse]
        top_tokens: list[LogprobTokenResponse]
        strategy: str
        fallback_reason: str | None = None

    class AutocompleteEvalResponse(BaseModel):
        results: list[AutocompleteEvalItemResponse]
        inference_ms: float

    app = FastAPI(title="Synarmo", version="0.1.0")

    _mount_ui(
        app,
        engine=engine,
        Request=Request,
        HTMLResponse=HTMLResponse,
        RedirectResponse=RedirectResponse,
        StaticFiles=StaticFiles,
        Jinja2Templates=Jinja2Templates,
        voice_backend=voice.backend,
    )

    @app.get("/health")
    def health() -> dict[str, object]:
        return {"status": "ok", **engine.runtime_diagnostics()}

    @app.post("/suggest", response_model=SuggestResponse)
    def suggest(request: SuggestRequest) -> SuggestResponse:
        suggestions = engine.suggest(text=request.text, context=request.context)
        return SuggestResponse(
            suggestions=[item.text for item in suggestions],
            scores=[item.score for item in suggestions],
        )

    @app.post("/voice")
    def voice_synthesize(request: VoiceRequest):
        try:
            output = voice.synthesize(request.text, backend=request.backend)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if output.audio is None:
            return {"backend": output.backend, "text": output.text}
        return Response(content=output.audio, media_type=output.media_type or "audio/wav")

    @app.get("/contexts")
    def list_contexts() -> dict[str, list[dict[str, str]]]:
        try:
            presets = context_store.list()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"contexts": [{"name": item.name, "text": item.text} for item in presets]}

    @app.put("/contexts/{name}")
    def save_context(name: str, request: ContextPresetRequest) -> dict[str, dict[str, str]]:
        if name != request.name:
            raise HTTPException(status_code=400, detail="Context name must match the URL.")
        try:
            preset = context_store.save(request.name, request.text)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"context": {"name": preset.name, "text": preset.text}}

    @app.post("/evaluate/autocomplete", response_model=AutocompleteEvalResponse)
    def evaluate_autocomplete(request: AutocompleteEvalRequest) -> AutocompleteEvalResponse:
        started = perf_counter()
        results = engine.evaluate_autocomplete(
            text=request.text,
            contexts=request.contexts,
            choices=request.choices,
            max_tokens=request.candidate_tokens,
            max_words=request.candidate_words,
            temperature=request.temperature,
            top_p=request.top_p,
            logprob_pool=request.logprob_pool,
            strategy=request.strategy,
        )
        return AutocompleteEvalResponse(
            results=[
                AutocompleteEvalItemResponse(
                    context=result.context,
                    prompt=result.prompt,
                    candidates=[
                        AutocompleteCandidateResponse(
                            text=candidate.text,
                            starter=candidate.starter,
                            rest=candidate.rest,
                            logprob=candidate.logprob,
                        )
                        for candidate in result.candidates
                    ],
                    top_tokens=[
                        LogprobTokenResponse(text=token.text, logprob=token.logprob)
                        for token in result.top_tokens
                    ],
                    strategy=result.strategy,
                    fallback_reason=result.fallback_reason,
                )
                for result in results
            ],
            inference_ms=round((perf_counter() - started) * 1000, 1),
        )

    @app.websocket("/ws/suggest")
    async def suggest_ws(websocket: WebSocket) -> None:
        await websocket.accept()
        while True:
            payload = await websocket.receive_json()
            request = SuggestRequest.model_validate(payload)
            suggestions = engine.suggest(text=request.text, context=request.context)
            await websocket.send_json(
                {
                    "suggestions": [item.text for item in suggestions],
                    "scores": [item.score for item in suggestions],
                }
            )

    return app


def _mount_ui(
    app,
    *,
    engine: SynarmoEngine,
    Request,
    HTMLResponse,
    RedirectResponse,
    StaticFiles,
    Jinja2Templates,
    voice_backend: VoiceBackendName,
) -> None:
    if not _UI_TEMPLATES_DIR.exists():
        return
    if not _UI_STATIC_DIR.exists():
        return

    templates = Jinja2Templates(directory=str(_UI_TEMPLATES_DIR))
    app.mount("/static", StaticFiles(directory=str(_UI_STATIC_DIR)), name="synarmo-ui-static")

    @app.get("/ui", response_class=HTMLResponse)
    def synarmo_ui(request: Request):  # type: ignore[misc]
        return templates.TemplateResponse(
            request,
            "synarmo.html",
            {
                "compose_defaults": _compose_defaults(engine),
                "voice_backend": voice_backend,
            },
        )

    @app.get("/")
    def synarmo_ui_root():  # type: ignore[misc]
        return RedirectResponse(url="/ui")


def _compose_defaults(engine: SynarmoEngine) -> dict[str, int | float | str]:
    return {
        "choices": engine.config.max_suggestions,
        "candidate_tokens": engine.config.max_tokens,
        "candidate_words": engine.config.max_suggestion_words,
        "temperature": engine.config.temperature,
        "top_p": engine.config.top_p,
        "logprob_pool": engine.config.logprob_pool,
        "strategy": engine.config.autocomplete_strategy,
    }
