import sys
import types
from hashlib import sha256

from synarmo.models.base import GenerationOptions
from synarmo.models.llama_cpp_backend import LlamaCppBackend, _BatchedAutocompleteSession


def fake_llama_cpp_module(*, supports_gpu_offload: bool = False, model_layers: int = 16):
    return types.SimpleNamespace(
        llama_supports_gpu_offload=lambda: supports_gpu_offload,
        llama_model_n_layer=lambda model: model_layers,
    )


def test_llama_cpp_backend_uses_from_pretrained_for_repo_model(tmp_path, monkeypatch) -> None:
    calls = {}
    model = tmp_path / "llama.gguf"
    model.write_bytes(b"pinned model")

    class FakeLlama:
        def __init__(self, **kwargs):
            calls.update(kwargs)

        def __call__(self, *args, **kwargs):
            return {"choices": [{"text": "hello"}]}

    fake_module = types.SimpleNamespace(Llama=FakeLlama, llama_cpp=fake_llama_cpp_module())
    monkeypatch.setitem(sys.modules, "llama_cpp", fake_module)
    monkeypatch.setitem(
        sys.modules,
        "huggingface_hub",
        types.SimpleNamespace(hf_hub_download=lambda **kwargs: str(model)),
    )

    LlamaCppBackend(
        None,
        model_repo_id="hugging-quants/Llama-3.2-1B-Instruct-Q4_K_M-GGUF",
        model_filename="llama-3.2-1b-instruct-q4_k_m.gguf",
        model_revision="immutable-revision",
        model_sha256=sha256(model.read_bytes()).hexdigest(),
        models_cache_dir=tmp_path,
        n_ctx=1024,
    )

    assert calls == {
        "model_path": str(model),
        "n_ctx": 1024,
        "n_gpu_layers": 0,
        "logits_all": True,
        "verbose": False,
    }


def test_llama_cpp_backend_generate_passes_sampling_options(tmp_path, monkeypatch) -> None:
    calls = {}

    class FakeLlama:
        def __init__(self, **kwargs):
            pass

        def __call__(self, *args, **kwargs):
            calls.update(kwargs)
            return {"choices": [{"text": "hello"}]}

    model_path = tmp_path / "model.gguf"
    model_path.write_text("", encoding="utf-8")
    fake_module = types.SimpleNamespace(Llama=FakeLlama, llama_cpp=fake_llama_cpp_module())
    monkeypatch.setitem(sys.modules, "llama_cpp", fake_module)

    backend = LlamaCppBackend(model_path)
    backend.generate(
        "prompt",
        GenerationOptions(max_tokens=7, temperature=0.4, top_p=0.8, stop=["\n"]),
    )

    assert calls == {
        "max_tokens": 7,
        "temperature": 0.4,
        "top_p": 0.8,
        "stop": ["\n"],
    }


def test_llama_cpp_backend_passes_gpu_layers_to_local_model(tmp_path, monkeypatch) -> None:
    calls = {}

    class FakeLlama:
        def __init__(self, **kwargs):
            calls.update(kwargs)

        def __call__(self, *args, **kwargs):
            return {"choices": [{"text": "hello"}]}

    model_path = tmp_path / "model.gguf"
    model_path.write_text("", encoding="utf-8")
    fake_module = types.SimpleNamespace(
        Llama=FakeLlama,
        llama_cpp=fake_llama_cpp_module(supports_gpu_offload=True),
    )
    monkeypatch.setitem(sys.modules, "llama_cpp", fake_module)

    backend = LlamaCppBackend(model_path, n_gpu_layers=-1, verbose=True)

    assert calls["n_gpu_layers"] == -1
    assert calls["verbose"] is True
    diagnostics = backend.diagnostics()
    assert {key: value for key, value in diagnostics.items() if key != "infrastructure"} == {
        "n_gpu_layers": -1,
        "requested_gpu_layers": "all",
        "gpu_offload_supported": True,
        "llama_verbose": True,
    }
    assert diagnostics["infrastructure"]["model_file_bytes"] == 0
    assert diagnostics["infrastructure"]["kv_cache_tokens_current"] is None
    assert diagnostics["infrastructure"]["kv_cache_tokens_max"] is None
    assert diagnostics["infrastructure"]["model_architecture"]["layers"] is None


def test_batched_prefill_uses_logits_from_the_final_prompt_token() -> None:
    session = object.__new__(_BatchedAutocompleteSession)
    session._n_batch = 2
    decoded_entries = []

    def decode(entries, *, output_indexes=None):  # noqa: ANN001
        decoded_entries.append((entries, output_indexes))
        return [[float(entries[index][0])] for index in output_indexes]

    session._decode = decode

    assert session._prefill([10, 11, 12]) == [12.0]
    assert decoded_entries == [
        ([(10, 0, 0), (11, 1, 0)], [1]),
        ([(12, 2, 0)], [0]),
    ]


def test_batched_session_reuses_root_prefix_and_invalidates_only_changed_suffix() -> None:
    session = object.__new__(_BatchedAutocompleteSession)
    session._root_tokens = [1, 2, 3]
    session._root_logits = [3.0]
    removed = []
    prefills = []
    session._ctx = types.SimpleNamespace(
        kv_cache_seq_rm=lambda sequence, start, end: removed.append((sequence, start, end))
    )

    def prefill(tokens, *, offset=0):  # noqa: ANN001
        prefills.append((tokens, offset))
        return [float(tokens[-1])]

    session._prefill = prefill

    assert session._update_root([1, 2, 3]) == [3.0]
    assert prefills == []
    assert removed == []

    assert session._update_root([1, 2, 3, 4]) == [4.0]
    assert removed == [(0, 3, -1)]
    assert prefills == [([4], 3)]

    assert session._update_root([1, 9, 10]) == [10.0]
    assert removed[-1] == (0, 1, -1)
    assert prefills[-1] == ([9, 10], 1)

    # A shortened prompt re-decodes only its final retained token to obtain the
    # correct next-token distribution.
    assert session._update_root([1, 9]) == [9.0]
    assert removed[-1] == (0, 1, -1)
    assert prefills[-1] == ([9], 1)
