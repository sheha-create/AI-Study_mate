"""Passage retrieval with workspace scoping and an evidence floor (FR-02/FR-06).

The retriever embeds the query with the same model used for indexing,
searches ChromaDB with cosine similarity and drops passages below the
configured evidence threshold. Thresholding alone cannot prove grounding
(PRD: "similarity alone is insufficient") - the LLM abstention check in
RAGService is the second gate.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np

from config import get_settings
from services.embedding_service import EmbeddingService, get_embedding_service
from services.vector_store import VectorStore, get_vector_store
from utils.error_handler import RetrievalError
from utils.logger import get_logger
from utils.validators import validate_workspace_id

logger = get_logger("retriever")


@dataclass
class Passage:
    """A retrieved evidence passage with resolved citation metadata."""

    chunk_id: str
    text: str
    file_name: str
    page_number: int
    document_id: str
    score: float  # cosine similarity in [-1, 1]

    @property
    def citation(self) -> str:
        return f"{self.file_name}, p. {self.page_number}"


class Retriever:
    def __init__(
        self,
        vector_store: VectorStore | None = None,
        embedding_service: EmbeddingService | None = None,
        top_k: int | None = None,
        min_similarity: float | None = None,
    ):
        settings = get_settings()
        self.vector_store = vector_store or get_vector_store()
        self.embedding_service = embedding_service or get_embedding_service()
        self.top_k = top_k or settings.top_k
        self.min_similarity = (
            settings.evidence_min_similarity if min_similarity is None else min_similarity
        )

    def retrieve(
        self,
        query: str,
        workspace_id: str,
        document_ids: Iterable[str] | None = None,
        top_k: int | None = None,
    ) -> list[Passage]:
        """Return supporting passages, strongest first; empty when unsupported."""
        validate_workspace_id(workspace_id)
        k = top_k or self.top_k
        vector = self.embedding_service.encode_one(query)
        raw = self.vector_store.query(
            embedding=vector,
            workspace_id=workspace_id,
            document_ids=document_ids,
            top_k=k,
        )
        passages: list[Passage] = []
        for item in raw:
            # Chroma cosine distance -> similarity
            score = 1.0 - float(item["distance"])
            if score < self.min_similarity:
                continue
            passages.append(
                Passage(
                    chunk_id=item["chunk_id"],
                    text=item["text"],
                    file_name=item["file_name"],
                    page_number=item["page_number"],
                    document_id=item["document_id"],
                    score=score,
                )
            )
        logger.debug(
            "retrieve: %d raw -> %d above threshold %.2f",
            len(raw),
            len(passages),
            self.min_similarity,
        )
        return passages


def get_retriever() -> Retriever:
    """Default retriever wired to the singletons."""
    return Retriever()
