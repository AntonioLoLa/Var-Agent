"""Vector index: FAISS inner product, with a numpy fallback when faiss is missing."""

from __future__ import annotations

import logging
from typing import Protocol

import numpy as np

logger = logging.getLogger(__name__)


class VectorIndex(Protocol):
    def search(self, query: np.ndarray, top_k: int) -> list[tuple[int, float]]: ...


class FaissFlatIndex:
    """Cosine similarity via inner product on normalised vectors."""

    def __init__(self, vectors: np.ndarray) -> None:
        import faiss

        self._faiss = faiss
        dimension = vectors.shape[1]
        self._index = faiss.IndexFlatIP(dimension)
        self._index.add(np.ascontiguousarray(vectors, dtype=np.float32))

    def search(self, query: np.ndarray, top_k: int) -> list[tuple[int, float]]:
        query = np.ascontiguousarray(query.reshape(1, -1), dtype=np.float32)
        scores, indices = self._index.search(query, top_k)
        return [(int(i), float(s)) for i, s in zip(indices[0], scores[0], strict=True) if i != -1]


class NumpyBruteForceIndex:
    def __init__(self, vectors: np.ndarray) -> None:
        self._vectors = np.ascontiguousarray(vectors, dtype=np.float32)

    def search(self, query: np.ndarray, top_k: int) -> list[tuple[int, float]]:
        scores = self._vectors @ query.reshape(-1)
        top_k = min(top_k, len(scores))
        top_indices = np.argsort(-scores)[:top_k]
        return [(int(i), float(scores[i])) for i in top_indices]


def build_index(vectors: np.ndarray) -> VectorIndex:
    try:
        return FaissFlatIndex(vectors)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Falling back to NumpyBruteForceIndex — faiss unavailable (%s: %s). "
            "Fine for this project's small law corpus; install faiss-cpu for larger corpora.",
            type(exc).__name__,
            exc,
        )
        return NumpyBruteForceIndex(vectors)
