"""Understand Concepts service (FR-03): simple explanations with examples."""
from __future__ import annotations

from typing import Iterable, Optional

from models.response import ExplanationPayload
from services.rag_service import RAGService, get_rag_service


class ExplanationService:
    """Generates simple, grounded explanations of a topic."""

    def __init__(self, rag: RAGService | None = None):
        self.rag = rag or get_rag_service()

    def explain(
        self,
        topic: str,
        workspace_id: str,
        document_ids: Optional[Iterable[str]] = None,
    ) -> ExplanationPayload:
        return self.rag.explain(topic, workspace_id, document_ids)


def get_explanation_service() -> ExplanationService:
    return ExplanationService()
