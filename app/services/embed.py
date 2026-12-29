"""Local semantic embeddings for ad-hoc search (--semantic mode).

Uses a small local sentence-transformers model, so no API key is needed.
The model is loaded lazily and cached for the process lifetime; the
sentence-transformers dependency is only imported when actually used, so
the rest of the project runs without it installed.
"""

import logging

import numpy as np

logger = logging.getLogger(__name__)

_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
_model = None


def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model %s", _MODEL_NAME)
        _model = SentenceTransformer(_MODEL_NAME)
    return _model


def embed(texts: list[str]) -> np.ndarray:
    """Embed texts; returns unit-normalized vectors (dot product = cosine)."""
    model = get_model()
    return model.encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=False,
        convert_to_numpy=True,
    )
