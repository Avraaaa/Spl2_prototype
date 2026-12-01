import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import embedding


def test_concurrent_first_load_constructs_one_model(monkeypatch):
    monkeypatch.setenv("ML_MODEL_ENABLED", "1")
    embedding.clear_model_cache()
    calls = []
    model = object()

    def build_model():
        calls.append(True)
        time.sleep(0.03)
        return model

    monkeypatch.setattr(embedding, "_build_local_sentence_transformer", build_model)
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            models = list(pool.map(lambda _: embedding.load_local_sentence_transformer(), range(8)))
        assert all(loaded is model for loaded in models)
        assert len(calls) == 1
    finally:
        embedding.clear_model_cache()


def test_failed_load_is_cached_until_cooldown_then_retried(monkeypatch):
    monkeypatch.setenv("ML_MODEL_ENABLED", "1")
    monkeypatch.setattr(embedding, "_FAILURE_COOLDOWN_SECONDS", 0.01)
    embedding.clear_model_cache()
    calls = []
    model = object()

    def fail_then_succeed():
        calls.append(True)
        if len(calls) == 1:
            raise RuntimeError("synthetic load failure")
        return model

    monkeypatch.setattr(embedding, "_build_local_sentence_transformer", fail_then_succeed)
    try:
        with pytest.raises(RuntimeError, match="synthetic load failure"):
            embedding.load_local_sentence_transformer()
        with pytest.raises(RuntimeError, match="synthetic load failure"):
            embedding.load_local_sentence_transformer()
        assert len(calls) == 1

        time.sleep(0.02)
        assert embedding.load_local_sentence_transformer() is model
        assert len(calls) == 2
    finally:
        embedding.clear_model_cache()
