from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

BackendName = Literal["mock", "llama-cpp"]
VoiceBackendName = Literal["browser", "openai"]
AutocompleteStrategy = Literal["sequential", "batch_speculative"]

DEFAULT_MODELS_CACHE = Path("~/models/synarmo")
ENV_FILE = ".env"
LOCAL_MODELS_CACHE_ENV = "LOCAL_MODELS_CACHE"
MODEL_ENV = "SYNARMO_MODEL"
MODEL_PATH_ENV = "SYNARMO_MODEL_PATH"
MODEL_REPO_ID_ENV = "SYNARMO_MODEL_REPO_ID"
MODEL_REVISION_ENV = "SYNARMO_MODEL_REVISION"
MODEL_SHA256_ENV = "SYNARMO_MODEL_SHA256"
PINNED_LLAMA_3_2_1B_REPO = "QuantFactory/Llama-3.2-1B-GGUF"
PINNED_LLAMA_3_2_1B_FILENAME = "Llama-3.2-1B.Q4_K_M.gguf"
PINNED_LLAMA_3_2_1B_REVISION = "4d1423f9c6e3ed6b48b20b9bf9fcf8dee4f16cdb"
PINNED_LLAMA_3_2_1B_SHA256 = "ac81ee4bf5b82d94f380a87fd48560254b970107a94b6f228b2a36991853af60"
MAX_SUGGESTIONS_ENV = "SYNARMO_MAX_SUGGESTIONS"
MAX_TOKENS_ENV = "SYNARMO_MAX_TOKENS"
MAX_SUGGESTION_WORDS_ENV = "SYNARMO_MAX_SUGGESTION_WORDS"
TEMPERATURE_ENV = "SYNARMO_TEMPERATURE"
TOP_P_ENV = "SYNARMO_TOP_P"
LOGPROB_POOL_ENV = "SYNARMO_LOGPROB_POOL"
AUTOCOMPLETE_STRATEGY_ENV = "SYNARMO_AUTOCOMPLETE_STRATEGY"
N_GPU_LAYERS_ENV = "SYNARMO_N_GPU_LAYERS"
LLAMA_VERBOSE_ENV = "SYNARMO_LLAMA_VERBOSE"
VOICE_BACKEND_ENV = "SYNARMO_VOICE_BACKEND"
OPENAI_TTS_MODEL_ENV = "SYNARMO_OPENAI_TTS_MODEL"
OPENAI_TTS_VOICE_ENV = "SYNARMO_OPENAI_TTS_VOICE"
OPENAI_TTS_INSTRUCTIONS_ENV = "SYNARMO_OPENAI_TTS_INSTRUCTIONS"


def load_env_file(path: str | Path = ENV_FILE) -> None:
    env_path = Path(path)
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


def configured_models_cache() -> Path:
    value = os.getenv(LOCAL_MODELS_CACHE_ENV)
    return Path(value).expanduser() if value else DEFAULT_MODELS_CACHE.expanduser()


def configured_model_path(model_path: str | Path | None = None) -> Path | None:
    if model_path:
        return Path(model_path).expanduser()

    value = _env_model()
    if value is None:
        return None

    value = value.expanduser()
    if value.is_absolute():
        return value
    return configured_models_cache() / value


def configured_model_filename(model_path: str | Path | None = None) -> str | None:
    if model_path:
        return Path(model_path).name

    value = _env_model()
    return value.name if value else None


def configured_model_repo_id() -> str | None:
    value = os.getenv(MODEL_REPO_ID_ENV)
    return value.strip() if value and value.strip() else None


def configured_model_revision() -> str | None:
    value = os.getenv(MODEL_REVISION_ENV)
    if value and value.strip():
        return value.strip()
    return _pinned_model_value(PINNED_LLAMA_3_2_1B_REVISION)


def configured_model_sha256() -> str | None:
    value = os.getenv(MODEL_SHA256_ENV)
    if value and value.strip():
        return value.strip().lower()
    return _pinned_model_value(PINNED_LLAMA_3_2_1B_SHA256)


def _pinned_model_value(value: str) -> str | None:
    if configured_model_repo_id() != PINNED_LLAMA_3_2_1B_REPO:
        return None
    return value if configured_model_filename() == PINNED_LLAMA_3_2_1B_FILENAME else None


def _env_model() -> Path | None:
    value = os.getenv(MODEL_ENV) or os.getenv(MODEL_PATH_ENV)
    return Path(value) if value else None


def configured_max_suggestions() -> int:
    value = os.getenv(MAX_SUGGESTIONS_ENV)
    return int(value) if value else 3


def configured_max_tokens() -> int:
    value = os.getenv(MAX_TOKENS_ENV)
    return int(value) if value else 5


def configured_max_suggestion_words() -> int:
    value = os.getenv(MAX_SUGGESTION_WORDS_ENV)
    return int(value) if value else 4


def configured_temperature() -> float:
    value = os.getenv(TEMPERATURE_ENV)
    return float(value) if value else 0.25


def configured_top_p() -> float:
    value = os.getenv(TOP_P_ENV)
    return float(value) if value else 0.95


def configured_logprob_pool() -> int:
    value = os.getenv(LOGPROB_POOL_ENV)
    return int(value) if value else 24


def configured_autocomplete_strategy() -> AutocompleteStrategy:
    value = os.getenv(AUTOCOMPLETE_STRATEGY_ENV, "sequential").strip().lower()
    if value not in {"sequential", "batch_speculative"}:
        raise ValueError(
            f"{AUTOCOMPLETE_STRATEGY_ENV} must be sequential or batch_speculative"
        )
    return value  # type: ignore[return-value]


def configured_n_gpu_layers() -> int:
    value = os.getenv(N_GPU_LAYERS_ENV)
    return int(value) if value else 0


def configured_llama_verbose() -> bool:
    value = os.getenv(LLAMA_VERBOSE_ENV)
    return value is not None and value.strip().lower() in {"1", "true", "yes", "on"}


def configured_voice_backend() -> VoiceBackendName:
    value = os.getenv(VOICE_BACKEND_ENV, "browser").strip().lower()
    if value not in {"browser", "openai"}:
        raise ValueError(f"{VOICE_BACKEND_ENV} must be browser or openai")
    return value  # type: ignore[return-value]


def configured_openai_tts_model() -> str:
    return os.getenv(OPENAI_TTS_MODEL_ENV, "gpt-4o-mini-tts").strip()


def configured_openai_tts_voice() -> str:
    return os.getenv(OPENAI_TTS_VOICE_ENV, "marin").strip()


def configured_openai_tts_instructions() -> str | None:
    value = os.getenv(OPENAI_TTS_INSTRUCTIONS_ENV)
    return value.strip() if value and value.strip() else None


@dataclass(slots=True)
class SynarmoConfig:
    backend: BackendName = "mock"
    model_path: Path | None = None
    model_repo_id: str | None = None
    model_filename: str | None = None
    model_revision: str | None = None
    model_sha256: str | None = None
    models_cache_dir: Path = field(default_factory=configured_models_cache)
    profile: str = "default"
    max_suggestions: int = field(default_factory=configured_max_suggestions)
    max_latency_ms: int = 100
    context_window: int = 2048
    style_adaptation: bool = True
    temperature: float = field(default_factory=configured_temperature)
    top_p: float = field(default_factory=configured_top_p)
    max_tokens: int = field(default_factory=configured_max_tokens)
    max_suggestion_words: int = field(default_factory=configured_max_suggestion_words)
    logprob_pool: int = field(default_factory=configured_logprob_pool)
    autocomplete_strategy: AutocompleteStrategy = field(
        default_factory=configured_autocomplete_strategy
    )
    n_gpu_layers: int = field(default_factory=configured_n_gpu_layers)
    llama_verbose: bool = field(default_factory=configured_llama_verbose)
    stop: list[str] = field(default_factory=lambda: ["\n\n"])
    profiles_dir: Path = Path("profiles")

    def __post_init__(self) -> None:
        self.models_cache_dir = self.models_cache_dir.expanduser()
        if self.model_path is not None:
            self.model_path = self.model_path.expanduser()
        if not 1 <= self.max_suggestions <= 10:
            raise ValueError("max_suggestions must be between 1 and 10")
        if self.max_latency_ms < 1:
            raise ValueError("max_latency_ms must be positive")
        if self.context_window < 128:
            raise ValueError("context_window must be at least 128")
        if not 0.0 <= self.temperature <= 2.0:
            raise ValueError("temperature must be between 0.0 and 2.0")
        if not 0.0 < self.top_p <= 1.0:
            raise ValueError("top_p must be greater than 0.0 and at most 1.0")
        if not 1 <= self.max_tokens <= 128:
            raise ValueError("max_tokens must be between 1 and 128")
        if not 1 <= self.max_suggestion_words <= 20:
            raise ValueError("max_suggestion_words must be between 1 and 20")
        if not 1 <= self.logprob_pool <= 50:
            raise ValueError("logprob_pool must be between 1 and 50")
        if self.n_gpu_layers < -1:
            raise ValueError("n_gpu_layers must be -1 or greater")
        if self.model_sha256 is not None and (
            len(self.model_sha256) != 64
            or any(character not in "0123456789abcdef" for character in self.model_sha256.lower())
        ):
            raise ValueError("model_sha256 must be a 64-character lowercase SHA-256 hex digest")

    def resolved_profile_dir(self) -> Path:
        return self.profiles_dir.expanduser().resolve() / self.profile

    def copy_with(self, **updates: object) -> "SynarmoConfig":
        return replace(self, **updates)
