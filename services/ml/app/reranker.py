"""Optional local cross-encoder reranker; model files are never downloaded."""

import math
import os
import threading
import time
from pathlib import Path

_lock = threading.Lock()
_model = None
_failure: Exception | None = None
_expires = 0.0
_FAILURE_COOLDOWN_SECONDS = 30.0


def _build_local_cross_encoder():
    if os.getenv("ML_MODEL_ENABLED") != "1" or os.getenv("ML_RERANKER_ENABLED") != "1":
        raise RuntimeError("Local reranker disabled")
    models_dir = Path(
        os.getenv("ML_MODELS_DIR", Path(__file__).resolve().parents[3] / "models")
    ).resolve()
    path = Path(
        os.getenv("ML_RERANKER_PATH", models_dir / "mmarco-mMiniLMv2-L12-H384-v1")
    ).resolve()
    if not path.is_dir():
        raise RuntimeError("Local reranker directory is missing")
    import torch
    from sentence_transformers import CrossEncoder

    return CrossEncoder(
        str(path),
        activation_fn=torch.nn.Sigmoid(),
        model_kwargs={"local_files_only": True},
    )


def clear_reranker_cache() -> None:
    global _model, _failure, _expires
    with _lock:
        _model, _failure, _expires = None, None, 0.0


def load_local_cross_encoder():
    global _model, _failure, _expires
    if os.getenv("ML_MODEL_ENABLED") != "1" or os.getenv("ML_RERANKER_ENABLED") != "1":
        raise RuntimeError("Local reranker disabled")
    with _lock:
        if _model is not None:
            return _model
        if _failure is not None and time.monotonic() < _expires:
            raise _failure
        try:
            _model = _build_local_cross_encoder()
            _failure = None
            return _model
        except Exception as exc:
            _failure = exc
            _expires = time.monotonic() + _FAILURE_COOLDOWN_SECONDS
            raise


def rerank_scores(query: str, candidates: list[str]) -> list[float]:
    model = load_local_cross_encoder()
    scores = model.predict(
        [(query, candidate) for candidate in candidates], batch_size=32, show_progress_bar=False
    )
    values = [float(score) for score in scores]
    return [min(1.0, max(0.0, score)) if math.isfinite(score) else 0.0 for score in values]
