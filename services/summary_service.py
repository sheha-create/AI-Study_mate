"""Summaries & Revision service (FR-03): topic summaries and quick revision points."""
from __future__ import annotations

from typing import Iterable, Optional

from models.response import SummaryPayload
from services.rag_service import RAGService, get_rag_service


class SummaryService:
    """Generates grounded revision summaries."""

    def __init__(self, rag: RAGService | None = None):
        self.rag = rag or get_rag_service()

    def summarize(
        self,
        topic: str,
        workspace_id: str,
        document_ids: Optional[Iterable[str]] = None,
    ) -> SummaryPayload:
        return self.rag.summarize(topic, workspace_id, document_ids)


def get_summary_service() -> SummaryService:
    return SummaryService()
