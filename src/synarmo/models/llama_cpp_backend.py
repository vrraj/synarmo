from __future__ import annotations

from hashlib import sha256
import logging
from heapq import nlargest
from math import exp, log
from pathlib import Path
from typing import Any

from synarmo.autocomplete_eval import (
    AutocompleteCandidate,
    AutocompleteEvaluation,
    LogprobToken,
    build_autocomplete_prompt,
    evaluate_with_llama,
    normalize_candidate,
)
from synarmo.infrastructure import collect_infrastructure_diagnostics
from synarmo.models.base import GenerationOptions


logger = logging.getLogger(__name__)


class LlamaCppBackend:
    name = "llama-cpp"

    def __init__(
        self,
        model_path: Path | None,
        *,
        model_repo_id: str | None = None,
        model_filename: str | None = None,
        model_revision: str | None = None,
        model_sha256: str | None = None,
        models_cache_dir: Path | None = None,
        n_ctx: int = 2048,
        n_gpu_layers: int = 0,
        verbose: bool = False,
    ) -> None:
        self.n_gpu_layers = n_gpu_layers
        self.verbose = verbose
        self.gpu_offload_supported = False
        self._configured_model_path = model_path
        self._n_ctx = n_ctx
        self._speculative_session: _BatchedAutocompleteSession | None = None
        self._speculative_unavailable_reason: str | None = None
        try:
            from llama_cpp import Llama, llama_cpp
        except ImportError as exc:
            raise RuntimeError(
                "llama-cpp-python is not installed. Install with: pip install synarmo[llama]"
            ) from exc
        support_probe = getattr(llama_cpp, "llama_supports_gpu_offload", None)
        if support_probe is not None:
            self.gpu_offload_supported = bool(support_probe())

        if model_repo_id:
            if not model_filename:
                raise ValueError("SYNARMO_MODEL is required when SYNARMO_MODEL_REPO_ID is set")
            if not model_revision or not model_sha256:
                raise ValueError(
                    "SYNARMO_MODEL_REVISION and SYNARMO_MODEL_SHA256 are required "
                    "when downloading a model from Hugging Face."
                )
            try:
                from huggingface_hub import hf_hub_download
            except ImportError as exc:
                raise RuntimeError(
                    "huggingface-hub is required for a configured Hugging Face model."
                ) from exc
            logger.info(
                "Fetching Hugging Face model repo=%s revision=%s file=%s expected_sha256=%s",
                model_repo_id,
                model_revision,
                model_filename,
                model_sha256,
            )
            downloaded_path = Path(hf_hub_download(
                repo_id=model_repo_id,
                filename=model_filename,
                revision=model_revision,
                local_dir=str(models_cache_dir) if models_cache_dir else None,
            ))
            logger.info("Verifying downloaded model SHA-256 at %s", downloaded_path)
            actual_sha256 = _file_sha256(downloaded_path)
            if actual_sha256 != model_sha256:
                logger.error(
                    "Model SHA-256 verification failed expected=%s actual=%s",
                    model_sha256,
                    actual_sha256,
                )
                raise ValueError(
                    f"Downloaded model checksum mismatch: expected {model_sha256}, got {actual_sha256}."
                )
            logger.info("Model SHA-256 verified: %s", actual_sha256)
            self._configured_model_path = downloaded_path
            self._llm = Llama(
                model_path=str(downloaded_path),
                n_ctx=n_ctx,
                n_gpu_layers=n_gpu_layers,
                logits_all=True,
                verbose=verbose,
            )
            return

        if model_path is None:
            raise ValueError(
                "No llama.cpp model is configured. Set SYNARMO_MODEL_REPO_ID and "
                "SYNARMO_MODEL in .env for an auto-download, set SYNARMO_MODEL to "
                "a local GGUF filename/path, or pass model_path explicitly."
            )
        if not model_path.exists():
            raise FileNotFoundError(f"GGUF model not found: {model_path}")

        self._llm = Llama(
            model_path=str(model_path),
            n_ctx=n_ctx,
            n_gpu_layers=n_gpu_layers,
            logits_all=True,
            verbose=verbose,
        )

    def diagnostics(self) -> dict[str, object]:
        requested_layers: int | str = "all" if self.n_gpu_layers == -1 else self.n_gpu_layers
        diagnostics: dict[str, object] = {
            "n_gpu_layers": self.n_gpu_layers,
            "requested_gpu_layers": requested_layers,
            "gpu_offload_supported": self.gpu_offload_supported,
            "llama_verbose": self.verbose,
        }
        if self._speculative_session is not None:
            diagnostics["batch_speculative_available"] = True
        elif self._speculative_unavailable_reason:
            diagnostics["batch_speculative_available"] = False
            diagnostics["batch_speculative_unavailable_reason"] = (
                self._speculative_unavailable_reason
            )
        total_layers = self._model_layer_count()
        if total_layers is not None:
            diagnostics["model_layers"] = total_layers
        actual_context_window = self._actual_context_window()
        if actual_context_window is not None:
            diagnostics["actual_context_window"] = actual_context_window
        diagnostics["infrastructure"] = collect_infrastructure_diagnostics(
            model_path=self._model_path(),
            kv_cache_tokens_current=self._current_token_count(),
            kv_cache_tokens_max=actual_context_window,
        )
        diagnostics["infrastructure"]["model_architecture"] = self._model_architecture(
            actual_context_window=actual_context_window,
            total_layers=total_layers,
        )
        return diagnostics
    def _model_path(self) -> Path | None:
        if self._configured_model_path is not None:
            return self._configured_model_path
        value = getattr(self._llm, "model_path", None)
        return Path(value) if value else None

    def _current_token_count(self) -> int | None:
        try:
            return int(self._llm.n_tokens)
        except Exception:
            return None

    def _actual_context_window(self) -> int | None:
        try:
            return int(self._llm.n_ctx())
        except Exception:
            return None

    def _model_architecture(
        self, *, actual_context_window: int | None, total_layers: int | None
    ) -> dict[str, int | str | None]:
        metadata = getattr(self._llm, "metadata", {})
        if not isinstance(metadata, dict):
            metadata = {}
        architecture = _metadata_text(metadata, "general.architecture")
        prefix = f"{architecture}." if architecture else ""
        return {
            "architecture": architecture,
            "sequence_length": actual_context_window,
            "trained_sequence_length": _metadata_int(metadata, f"{prefix}context_length"),
            "vocabulary_size": self._vocabulary_size(metadata, prefix),
            "hidden_dimension": _metadata_int(metadata, f"{prefix}embedding_length"),
            "attention_heads": _metadata_int(metadata, f"{prefix}attention.head_count"),
            "key_value_attention_heads": _metadata_int(
                metadata, f"{prefix}attention.head_count_kv"
            ),
            "layers": total_layers,
        }

    def _vocabulary_size(self, metadata: dict[object, object], prefix: str) -> int | None:
        try:
            return int(self._llm.n_vocab())
        except Exception:
            return _metadata_int(metadata, f"{prefix}vocab_size")

    def _model_layer_count(self) -> int | None:
        try:
            from llama_cpp import llama_cpp

            return int(llama_cpp.llama_model_n_layer(self._llm.model))
        except Exception:
            return None

    def generate(self, prompt: str, options: GenerationOptions) -> str:
        result = self._llm(
            prompt,
            max_tokens=options.max_tokens,
            temperature=options.temperature,
            top_p=options.top_p,
            stop=options.stop or None,
        )
        return str(result["choices"][0]["text"])

    def evaluate_autocomplete(
        self,
        *,
        context: str,
        typed_text: str,
        choices: int = 3,
        max_tokens: int = 5,
        max_words: int = 1,
        temperature: float = 0.5,
        top_p: float = 0.95,
        logprob_pool: int = 24,
        strategy: str = "legacy_sequential",
    ) -> AutocompleteEvaluation:
        if strategy == "batch_speculative":
            if choices > _BatchedAutocompleteSession._MAX_BRANCHES:
                fallback = evaluate_with_llama(
                    self._llm,
                    context=context,
                    typed_text=typed_text,
                    choices=choices,
                    max_tokens=max_tokens,
                    max_words=max_words,
                    temperature=temperature,
                    top_p=top_p,
                    logprob_pool=logprob_pool,
                )
                return AutocompleteEvaluation(
                    context=fallback.context,
                    prompt=fallback.prompt,
                    candidates=fallback.candidates,
                    top_tokens=fallback.top_tokens,
                    strategy="sequential",
                    fallback_reason="The low-level comparison paths support at most 3 choices.",
                )
            try:
                evaluation = self._batch_speculative_session().evaluate(
                    context=context,
                    typed_text=typed_text,
                    choices=choices,
                    max_tokens=max_tokens,
                    max_words=max_words,
                    logprob_pool=logprob_pool,
                    strategy=strategy,
                    batch_branches=True,
                )
                return evaluation
            except (AttributeError, ImportError, RuntimeError, ValueError) as exc:
                # The normal completion path remains a reliable escape hatch for
                # older llama-cpp-python builds and unsupported model runtimes.
                self._speculative_unavailable_reason = str(exc)
                fallback = evaluate_with_llama(
                    self._llm,
                    context=context,
                    typed_text=typed_text,
                    choices=choices,
                    max_tokens=max_tokens,
                    max_words=max_words,
                    temperature=temperature,
                    top_p=top_p,
                    logprob_pool=logprob_pool,
                )
                return AutocompleteEvaluation(
                    context=fallback.context,
                    prompt=fallback.prompt,
                    candidates=fallback.candidates,
                    top_tokens=fallback.top_tokens,
                    strategy="sequential",
                    fallback_reason=f"Low-level comparison fallback: {exc}",
                )
        return evaluate_with_llama(
            self._llm,
            context=context,
            typed_text=typed_text,
            choices=choices,
            max_tokens=max_tokens,
            max_words=max_words,
            temperature=temperature,
            top_p=top_p,
            logprob_pool=logprob_pool,
        )

    def _batch_speculative_session(self) -> "_BatchedAutocompleteSession":
        if self._speculative_session is None:
            self._speculative_session = _BatchedAutocompleteSession(
                self._llm, n_ctx=self._n_ctx, verbose=self.verbose
            )
        return self._speculative_session


class _BatchedAutocompleteSession:
    """A four-sequence llama.cpp session used only for /ui experiments.

    Sequence 0 holds the current prompt and remains resident between compatible
    UI requests. Sequences 1--3 inherit that prefix and receive one candidate
    each. Branch sequences are discarded after every request; only the root is
    retained.
    """

    _ROOT_SEQUENCE = 0
    _MAX_BRANCHES = 3

    def __init__(self, llm: Any, *, n_ctx: int, verbose: bool) -> None:
        from llama_cpp import _internals, llama_cpp

        if not hasattr(llm, "_model"):
            raise RuntimeError("llama-cpp-python does not expose the low-level model handle")

        params = llama_cpp.llama_context_default_params()
        params.n_ctx = n_ctx
        params.n_batch = min(n_ctx, 512)
        params.n_ubatch = min(n_ctx, 512)
        params.n_seq_max = self._MAX_BRANCHES + 1
        params.kv_unified = True

        self._llm = llm
        self._llama_cpp = llama_cpp
        self._ctx = _internals.LlamaContext(model=llm._model, params=params, verbose=verbose)
        self._batch = _internals.LlamaBatch(
            n_tokens=int(params.n_batch), embd=0, n_seq_max=self._MAX_BRANCHES + 1, verbose=verbose
        )
        self._n_ctx = n_ctx
        self._n_batch = int(params.n_batch)
        self._n_vocab = int(llm.n_vocab())
        self._root_tokens: list[int] = []
        self._root_logits: list[float] | None = None

    def evaluate(
        self,
        *,
        context: str,
        typed_text: str,
        choices: int,
        max_tokens: int,
        max_words: int,
        logprob_pool: int,
        strategy: str,
        batch_branches: bool,
    ) -> AutocompleteEvaluation:
        prompt = build_autocomplete_prompt(context, typed_text)
        tokens = self._llm.tokenize(prompt.encode("utf-8"), add_bos=True, special=False)
        if not tokens:
            raise ValueError("The autocomplete prompt did not produce tokens")
        if len(tokens) > self._n_ctx:
            raise ValueError(f"Prompt requires {len(tokens)} tokens; context limit is {self._n_ctx}")

        try:
            root_logits = self._update_root(tokens)
            ranked = self._rank_logits(root_logits, logprob_pool)
            top_tokens = [
                LogprobToken(text=self._token_text(token), logprob=score)
                for token, score in ranked
            ]
            starters = self._select_starters(ranked, min(choices, self._MAX_BRANCHES))
            self._fork_root(prompt_tokens=len(tokens), branch_count=len(starters))
            candidates = self._decode_branches(
                prompt_tokens=len(tokens),
                starters=starters,
                max_tokens=max_tokens,
                max_words=max_words,
                batch_branches=batch_branches,
            )
            return AutocompleteEvaluation(
                context=context,
                prompt=prompt,
                candidates=candidates,
                top_tokens=top_tokens,
                strategy=strategy,
            )
        finally:
            # Suggestions are transient. Seq 0 remains available for the next
            # typed-text request, while the speculative branch rows are reclaimed.
            self._clear_branches()

    def _update_root(self, tokens: list[int]) -> list[float]:
        """Bring Seq 0 to ``tokens`` without rebuilding an unchanged prefix.

        llama.cpp owns the KV entries, but the application owns request identity.
        A token-prefix comparison makes ordinary typing an append-only update.
        Editing earlier text removes only the invalid suffix before decoding the
        replacement suffix.
        """
        common = _common_prefix_length(self._root_tokens, tokens)
        if common == len(tokens) == len(self._root_tokens) and self._root_logits is not None:
            return self._root_logits

        # If the new prompt is shorter than the cached prompt, retain everything
        # before its final token so that decoding that token produces fresh logits.
        # For an append or a mid-text edit, retain the shared token prefix.
        retained = common
        if common == len(tokens) and len(tokens) < len(self._root_tokens):
            retained = max(len(tokens) - 1, 0)

        if self._root_tokens:
            self._ctx.kv_cache_seq_rm(self._ROOT_SEQUENCE, retained, -1)
        suffix = tokens[retained:]
        if not suffix:
            raise RuntimeError("Unable to obtain logits for an empty prompt suffix")
        root_logits = self._prefill(suffix, offset=retained)
        self._root_tokens = list(tokens)
        self._root_logits = root_logits
        return root_logits

    def _clear_branches(self) -> None:
        for sequence in range(1, self._MAX_BRANCHES + 1):
            self._ctx.kv_cache_seq_rm(sequence, 0, -1)

    def _prefill(self, tokens: list[int], *, offset: int = 0) -> list[float]:
        logits: list[float] = []
        for chunk_start in range(0, len(tokens), self._n_batch):
            chunk = tokens[chunk_start : chunk_start + self._n_batch]
            logits = self._decode(
                [
                    (token, offset + chunk_start + index, self._ROOT_SEQUENCE)
                    for index, token in enumerate(chunk)
                ],
                output_indexes=[len(chunk) - 1],
            )
        # Only the final prompt token needs an output distribution.
        return logits[0]

    def _fork_root(self, *, prompt_tokens: int, branch_count: int) -> None:
        for sequence in range(1, branch_count + 1):
            self._ctx.kv_cache_seq_cp(
                self._ROOT_SEQUENCE, sequence, 0, prompt_tokens
            )

    def _decode_branches(
        self,
        *,
        prompt_tokens: int,
        starters: list[tuple[int, float]],
        max_tokens: int,
        max_words: int,
        batch_branches: bool = True,
    ) -> list[AutocompleteCandidate]:
        if not starters:
            return []
        entries = [(token, prompt_tokens, index + 1) for index, (token, _) in enumerate(starters)]
        logits = self._decode_branch_entries(entries, batched=batch_branches)
        generated: list[list[int]] = [[token] for token, _ in starters]
        active = [True] * len(starters)
        # Preserve the legacy API's behavior: it always allows at least one
        # continuation decode after the selected starter.
        continuation_steps = max(max_tokens - 1, 1)
        for step in range(continuation_steps):
            next_entries: list[tuple[int, int, int]] = []
            next_indexes: list[int] = []
            for index, branch_logits in enumerate(logits):
                if not active[index]:
                    continue
                token = max(range(self._n_vocab), key=branch_logits.__getitem__)
                token_text = self._token_text(token)
                if self._is_terminal(token, token_text):
                    active[index] = False
                    continue
                generated[index].append(token)
                next_entries.append((token, prompt_tokens + 1 + step, index + 1))
                next_indexes.append(index)
            if not next_entries:
                break
            decoded = self._decode_branch_entries(next_entries, batched=batch_branches)
            next_logits = logits[:]
            for index, branch_logits in zip(next_indexes, decoded, strict=True):
                next_logits[index] = branch_logits
            logits = next_logits

        candidates: list[AutocompleteCandidate] = []
        for index, ((starter, score), branch_tokens) in enumerate(zip(starters, generated, strict=True)):
            starter_text = self._token_text(starter)
            full_text = self._tokens_text(branch_tokens)
            candidates.append(
                AutocompleteCandidate(
                    text=normalize_candidate(full_text, max_words=max_words),
                    starter=starter_text,
                    rest=self._tokens_text(branch_tokens[1:]),
                    logprob=score,
                )
            )
        return candidates

    def _decode_branch_entries(
        self, entries: list[tuple[int, int, int]], *, batched: bool
    ) -> list[list[float]]:
        if batched:
            return self._decode(entries)
        return [self._decode([entry])[0] for entry in entries]

    def _decode(
        self, entries: list[tuple[int, int, int]], *, output_indexes: list[int] | None = None
    ) -> list[list[float]]:
        if len(entries) > self._n_batch:
            raise RuntimeError("llama.cpp batch capacity is smaller than the decode request")
        output_indexes = output_indexes if output_indexes is not None else list(range(len(entries)))
        output_index_set = set(output_indexes)
        self._batch.reset()
        batch = self._batch.batch
        batch.n_tokens = len(entries)
        for index, (token, position, sequence) in enumerate(entries):
            batch.token[index] = token
            batch.pos[index] = position
            batch.seq_id[index][0] = sequence
            batch.n_seq_id[index] = 1
            batch.logits[index] = index in output_index_set
        self._ctx.decode(self._batch)
        logits = self._ctx.get_logits()
        return [
            list(logits[index * self._n_vocab : (index + 1) * self._n_vocab])
            for index in range(len(output_indexes))
        ]

    def _rank_logits(self, logits: list[float], pool: int) -> list[tuple[int, float]]:
        selected = nlargest(pool, range(self._n_vocab), key=logits.__getitem__)
        maximum = max(logits)
        normalizer = maximum + log(sum(exp(value - maximum) for value in logits))
        return [(token, logits[token] - normalizer) for token in selected]

    def _select_starters(
        self, ranked: list[tuple[int, float]], choices: int
    ) -> list[tuple[int, float]]:
        seen_words: set[str] = set()
        starters: list[tuple[int, float]] = []
        for token, score in ranked:
            text = self._token_text(token)
            stripped = text.strip()
            if not stripped or self._is_terminal(token, text):
                continue
            word = stripped.split()[0].lower()
            if word in seen_words:
                continue
            seen_words.add(word)
            starters.append((token, score))
            if len(starters) == choices:
                break
        return starters

    def _token_text(self, token: int) -> str:
        return self._llm.detokenize([token]).decode("utf-8", errors="ignore")

    def _tokens_text(self, tokens: list[int]) -> str:
        return self._llm.detokenize(tokens).decode("utf-8", errors="ignore") if tokens else ""

    def _is_terminal(self, token: int, text: str) -> bool:
        return self._llama_cpp.llama_vocab_is_eog(self._llm._model.vocab, token) or any(
            stop in text for stop in ("\n", ".", "!", "?")
        )


def _metadata_text(metadata: dict[object, object], key: str) -> str | None:
    value = metadata.get(key)
    return str(value) if value is not None else None


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _metadata_int(metadata: dict[object, object], key: str) -> int | None:
    try:
        return int(metadata[key])
    except (KeyError, TypeError, ValueError):
        return None


def _common_prefix_length(left: list[int], right: list[int]) -> int:
    length = 0
    for left_token, right_token in zip(left, right, strict=False):
        if left_token != right_token:
            break
        length += 1
    return length
