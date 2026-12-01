"""Opt-in offline encoder adapter, not yet connected to a business endpoint.

Sentence-Transformers remains an explicit requirement of the eventual ML feature.
P5 must pin model revision, embedding dimensions, hardware and benchmark scores.
This code requires the optional requirements-model.txt environment.
"""

import os
import threading
import time
from pathlib import Path

_FAILURE_COOLDOWN_SECONDS = 30.0
_model_lock = threading.Lock()
_model = None
_load_failure: Exception | None = None
_failure_expires_at = 0.0


def _build_local_sentence_transformer():
    if os.environ.get("ML_MODEL_ENABLED") != "1":
        raise RuntimeError("ML inference disabled by default")
    models_dir = Path(
        os.environ.get("ML_MODELS_DIR", Path(__file__).resolve().parents[3] / "models")
    ).resolve()
    path = Path(os.environ.get("ML_MODEL_PATH", models_dir / "multilingual-e5-small")).resolve()
    if not path.is_dir():
        raise RuntimeError("Local model directory is missing; runtime downloads are forbidden")
    from sentence_transformers import SentenceTransformer  # optional heavy dependency

    trust_remote_code = path.name == "gte-multilingual-base" and path.is_relative_to(models_dir)
    return SentenceTransformer(
        str(path), local_files_only=True, trust_remote_code=trust_remote_code
    )


def clear_model_cache() -> None:
    """Clear process-local model state, primarily for isolated tests."""
    global _model, _load_failure, _failure_expires_at
    with _model_lock:
        _model = None
        _load_failure = None
        _failure_expires_at = 0.0


def load_local_sentence_transformer():
    """Load the model once, and briefly cache failures to avoid repeated slow retries."""
    global _model, _load_failure, _failure_expires_at
    # Keep the disabled check outside cached state so changing the opt-in flag takes effect
    # immediately and disabled startup never imports Sentence-Transformers.
    if os.environ.get("ML_MODEL_ENABLED") != "1":
        raise RuntimeError("ML inference disabled by default")

    with _model_lock:
        if _model is not None:
            return _model
        now = time.monotonic()
        if _load_failure is not None and now < _failure_expires_at:
            raise _load_failure
        _load_failure = None
        try:
            _model = _build_local_sentence_transformer()
            return _model
        except Exception as exc:
            _load_failure = exc
            _failure_expires_at = time.monotonic() + _FAILURE_COOLDOWN_SECONDS
            raise


# Preserve the existing test and operational cache-reset hook.
load_local_sentence_transformer.cache_clear = clear_model_cache
