"""Local embedding backends.

The primary backend uses `sentence-transformers` (all-MiniLM-L6-v2 by
default — 384-dim, ~90MB, CPU-friendly, no API key). It is imported lazily so
that importing this module never requires the model weights to be present.

A deterministic hashing fallback is provided for two reasons, both explicit
engineering decisions rather than accidents:
  1. This project must run with zero network access after the initial
     `pip install` — if the sentence-transformers model weights were never
     downloaded (e.g. a sandboxed CI runner), retrieval must degrade
     gracefully instead of crashing the whole agent.
  2. Unit tests for the retriever/agent should not depend on downloading a
     ~90MB model or on non-deterministic model output.

The fallback is a signed random-projection ("hashing trick") embedding: it
is not semantically meaningful the way a real sentence embedding is, but it
is deterministic, dependency-free and good enough for the small, keyword-
distinct law corpus used here. It is never silently used in production
without a log line explaining why.
"""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Protocol

import numpy as np

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    dimension: int

    def embed(self, texts: list[str]) -> np.ndarray: ...


class SentenceTransformerEmbedder:
    """Wraps `sentence_transformers.SentenceTransformer`. Imported lazily."""

    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model_name)
        get_dim = getattr(self._model, "get_embedding_dimension", None) or self._model.get_sentence_embedding_dimension
        self.dimension = get_dim()

    def embed(self, texts: list[str]) -> np.ndarray:
        vectors = self._model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
        return np.asarray(vectors, dtype=np.float32)


class HashingEmbedder:
    """Deterministic, dependency-free fallback embedder (see module docstring)."""

    def __init__(self, dimension: int = 384) -> None:
        self.dimension = dimension

    def _embed_one(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dimension, dtype=np.float32)
        tokens = _TOKEN_RE.findall(text.lower())
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = np.linalg.norm(vector)
        if norm > 0:
            vector /= norm
        return vector

    def embed(self, texts: list[str]) -> np.ndarray:
        return np.stack([self._embed_one(t) for t in texts])


def build_embedder(model_name: str) -> Embedder:
    """Factory that tries the real model first, falls back deterministically."""

    try:
        return SentenceTransformerEmbedder(model_name)
    except Exception as exc:  # noqa: BLE001 - broad on purpose, this is a graceful-degrade path
        logger.warning(
            "Falling back to the deterministic HashingEmbedder — could not load "
            "sentence-transformers model %r (%s: %s). Retrieval quality will be reduced; "
            "for full semantic search, ensure the model is downloaded (see README).",
            model_name,
            type(exc).__name__,
            exc,
        )
        return HashingEmbedder()
