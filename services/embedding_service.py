"""Local semantic embeddings via sentence-transformers (all-MiniLM-L6-v2).

The same model is used for indexing and querying (TRD section 4), producing
384-dimensional vectors.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Sequence

import numpy as np

from config import get_settings
from utils.error_handler import EmbeddingError
from utils.logger import get_logger

logger = get_logger("embedding_service")


class EmbeddingService:
    """Thin lazy wrapper around a SentenceTransformer model."""

    def __init__(self, model_name: str | None = None, batch_size: int | None = None):
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model
        self.batch_size = batch_size or settings.embedding_batch_size
        self._model = None

    @property
    def model(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:  # pragma: no cover
                raise EmbeddingError(
                    "sentence-transformers is not installed. Run: pip install -r requirements.txt",
                    cause=exc,
                ) from exc
            try:
                logger.info("Loading embedding model %s", self.model_name)
                self._model = SentenceTransformer(self.model_name)
            except Exception as exc:
                logger.error("Failed to load embedding model: %s", exc)
                raise EmbeddingError(
                    "The embedding model could not be loaded. Check your internet "
                    "connection on first run, then try again.",
                    cause=exc,
                ) from exc
        return self._model

    @property
    def tokenizer(self):
        """Real tokenizer of the model (used for chunk token counting)."""
        return getattr(self.model, "tokenizer", None)

    @property
    def dimension(self) -> int:
        return int(self.model.get_sentence_embedding_dimension())

    def encode(self, texts: Sequence[str]) -> np.ndarray:
        """Encode texts into a float32 matrix of unit-length vectors."""
        items = [t for t in texts if t is not None]
        if not items:
            return np.zeros((0, get_settings().embedding_dim), dtype=np.float32)
        try:
            vectors = self.model.encode(
                items,
                batch_size=self.batch_size,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
        except Exception as exc:
            logger.error("Embedding failed: %s", exc)
            raise EmbeddingError(
                "Could not compute embeddings for the supplied text. Please try again.",
                cause=exc,
            ) from exc
        return np.asarray(vectors, dtype=np.float32)

    def encode_one(self, text: str) -> np.ndarray:
        return self.encode([text])[0]


@lru_cache(maxsize=1)
def get_embedding_service() -> EmbeddingService:
    """Process-wide embedding service singleton."""
    return EmbeddingService()
