import sys
from types import ModuleType

from fastapi.testclient import TestClient

from app import reranker
from app.main import app

client = TestClient(app)


def test_cross_encoder_loader_requests_explicit_sigmoid(monkeypatch, tmp_path):
    monkeypatch.setenv("ML_MODEL_ENABLED", "1")
    monkeypatch.setenv("ML_RERANKER_ENABLED", "1")
    checkpoint = tmp_path / "model"
    checkpoint.mkdir()
    monkeypatch.setenv("ML_MODELS_DIR", str(tmp_path))
    monkeypatch.setenv("ML_RERANKER_PATH", str(checkpoint))
    calls = []

    class Sigmoid:
        pass

    class CrossEncoder:
        def __init__(self, path, **kwargs):
            calls.append((path, kwargs))

    torch_module = ModuleType("torch")
    torch_module.nn = ModuleType("torch.nn")
    torch_module.nn.Sigmoid = Sigmoid
    sentence_transformers = ModuleType("sentence_transformers")
    sentence_transformers.CrossEncoder = CrossEncoder
    monkeypatch.setitem(sys.modules, "torch", torch_module)
    monkeypatch.setitem(sys.modules, "sentence_transformers", sentence_transformers)

    reranker._build_local_cross_encoder()
    assert isinstance(calls[0][1]["activation_fn"], Sigmoid)
    assert calls[0][1]["model_kwargs"] == {"local_files_only": True}


def test_rerank_requires_service_token(monkeypatch):
    monkeypatch.setenv("ML_SHARED_TOKEN", "synthetic")
    assert (
        client.post("/internal/rerank", json={"query": "demo", "candidates": ["demo"]}).status_code
        == 403
    )


def test_rerank_masks_inputs_and_returns_probabilities(monkeypatch):
    monkeypatch.setenv("ML_SHARED_TOKEN", "synthetic")
    monkeypatch.setenv("ML_MODEL_ENABLED", "1")
    monkeypatch.setenv("ML_RERANKER_ENABLED", "1")
    seen = []

    class Model:
        def predict(self, pairs, **kwargs):
            seen.extend(pairs)
            assert kwargs["batch_size"] == 32
            return [0.83, 1.2]

    monkeypatch.setattr(reranker, "load_local_cross_encoder", lambda: Model())
    response = client.post(
        "/internal/rerank",
        headers={"X-Service-Token": "synthetic"},
        json={"query": "OTP 123456", "candidates": ["OTP 654321", "synthetic second"]},
    )
    assert response.status_code == 200
    assert response.json()["scores"] == [0.83, 1.0]
    assert "123456" not in str(seen) and "654321" not in str(seen)


def test_rerank_disabled_and_bounds(monkeypatch):
    monkeypatch.setenv("ML_SHARED_TOKEN", "synthetic")
    monkeypatch.setenv("ML_MODEL_ENABLED", "1")
    monkeypatch.setenv("ML_RERANKER_ENABLED", "0")
    headers = {"X-Service-Token": "synthetic"}
    assert (
        client.post(
            "/internal/rerank", headers=headers, json={"query": "demo", "candidates": ["demo"]}
        ).status_code
        == 503
    )
    assert (
        client.post(
            "/internal/rerank", headers=headers, json={"query": "demo", "candidates": []}
        ).status_code
        == 422
    )
