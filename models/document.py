"""Document / ingestion models."""
from __future__ import annotations

from pydantic import BaseModel, Field


class PageText(BaseModel):
    """Extracted text for a single one-based PDF page."""

    page_number: int = Field(ge=1)
    text: str = ""


class ExtractionResult(BaseModel):
    """Outcome of PDF text extraction."""

    pages: list[PageText] = Field(default_factory=list)
    total_pages: int = Field(ge=0)
    has_text: bool = False
    warnings: list[str] = Field(default_factory=list)


class ChunkRecord(BaseModel):
    """A retrievable passage with its citation metadata.

    chunk_id format follows the PRD example: ``doc001_page12_chunk03``.
    """

    chunk_id: str
    document_id: str
    workspace_id: str
    file_name: str
    page_number: int = Field(ge=1)
    chunk_index: int = Field(ge=0)
    text: str

    @classmethod
    def make_id(cls, document_id: str, page_number: int, chunk_index: int) -> str:
        return f"{document_id}_page{page_number}_chunk{chunk_index:02d}"


class DocumentRecord(BaseModel):
    """Row of the ``documents`` table."""

    document_id: str
    workspace_id: str
    file_name: str
    file_hash: str
    total_pages: int = Field(ge=0)
    status: str
    uploaded_at: str = ""
