"""Ingestion orchestrator (TRD section 4 - ingestion flow).

validate -> hash/duplicate check -> extract -> chunk -> embed -> index ->
persist metadata. Progress callbacks keep the UI informed; failures are
cleaned up (partial vectors and files removed, status recorded as failed).
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from config import Settings, get_settings
from database import repository as repo
from models.document import DocumentRecord
from services import pdf_processor
from services.embedding_service import EmbeddingService, get_embedding_service
from services.text_chunker import build_chunks, make_token_counter
from services.vector_store import VectorStore, get_vector_store
from utils import constants
from utils.error_handler import PDFProcessingError, StudyMateError, ValidationError
from utils.logger import get_logger

logger = get_logger("ingestion_service")

ProgressCallback = Callable[[str, float], None]


def _noop_progress(phase: str, fraction: float) -> None:  # pragma: no cover
    pass


def ingest_upload(
    workspace_id: str,
    file_name: str,
    data: bytes,
    progress: Optional[ProgressCallback] = None,
    *,
    vector_store: Optional[VectorStore] = None,
    embedding_service: Optional[EmbeddingService] = None,
    settings: Optional[Settings] = None,
) -> DocumentRecord:
    """Process one uploaded PDF end to end and return the stored record."""
    settings = settings or get_settings()
    progress = progress or _noop_progress
    store = vector_store or get_vector_store()
    embedder = embedding_service or get_embedding_service()

    # 1. Validate type / size / magic header.
    progress("Validating PDF", 0.05)
    safe_name = pdf_processor.validate_upload(file_name, data)
    file_hash = pdf_processor.compute_file_hash(data)

    # 2. Duplicate detection by content hash (prevent duplicate indexing).
    existing = repo.get_document_by_hash(workspace_id, file_hash)
    if existing is not None:
        if existing["status"] == constants.DOC_STATUS_INDEXED:
            raise ValidationError(constants.ERROR_MESSAGES["duplicate"])
        # Previous attempt failed - clear it and retry cleanly.
        store.delete_document(existing["document_id"], workspace_id)
        repo.delete_document(existing["document_id"], workspace_id)

    # 3. Persist the file and a processing record.
    progress("Saving file", 0.15)
    record = repo.add_document(
        workspace_id=workspace_id,
        file_name=safe_name,
        file_hash=file_hash,
        total_pages=0,
        status=constants.DOC_STATUS_PROCESSING,
    )
    document_id = record["document_id"]
    file_path: Path | None = None

    try:
        # 4. Extract page text (preserves page numbers).
        progress("Extracting text", 0.3)
        file_path = pdf_processor.save_upload(data, settings.uploads_dir, document_id, safe_name)
        extraction = pdf_processor.extract_pdf_text(file_path)
        if not extraction.has_text:
            raise PDFProcessingError(constants.ERROR_MESSAGES["empty_text"])
        for warning in extraction.warnings:
            logger.warning("PDF warning for %s: %s", safe_name, warning)

        # 5. Sentence-aware chunking, within pages.
        progress("Chunking pages", 0.5)
        counter = make_token_counter(embedder)
        chunks = build_chunks(
            document_id=document_id,
            workspace_id=workspace_id,
            file_name=safe_name,
            pages=extraction.pages,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            counter=counter,
        )
        if not chunks:
            raise PDFProcessingError(constants.ERROR_MESSAGES["empty_text"])

        # 6. Embed in batches and index in ChromaDB.
        progress("Creating embeddings", 0.65)
        vectors = embedder.encode([chunk.text for chunk in chunks])
        progress("Indexing vectors", 0.85)
        store.add_chunks(chunks, vectors)

        # 7. Finalize metadata.
        progress("Finishing", 0.95)
        repo.update_document_status(document_id, constants.DOC_STATUS_INDEXED, workspace_id)
        repo.update_document_pages(document_id, extraction.total_pages, workspace_id)
    except StudyMateError:
        _cleanup_failed(store, workspace_id, document_id, file_path)
        raise
    except Exception as exc:  # unexpected: keep the app alive, record failure
        logger.exception("Ingestion failed for %s", safe_name)
        _cleanup_failed(store, workspace_id, document_id, file_path)
        raise StudyMateError(constants.ERROR_MESSAGES["db_failure"], cause=exc) from exc

    progress("Done", 1.0)
    stored = repo.get_document(document_id, workspace_id)
    return DocumentRecord(**{k: stored[k] for k in DocumentRecord.model_fields if k in stored})


def _cleanup_failed(
    store: VectorStore, workspace_id: str, document_id: str, file_path: Path | None
) -> None:
    """Remove partial artifacts of a failed ingestion attempt."""
    try:
        store.delete_document(document_id, workspace_id)
    except Exception:  # pragma: no cover
        logger.warning("Could not clean vectors for %s", document_id)
    try:
        if file_path is not None and file_path.exists():
            file_path.unlink()
    except OSError:  # pragma: no cover
        logger.warning("Could not remove file %s", file_path)
    try:
        repo.update_document_status(document_id, constants.DOC_STATUS_FAILED, workspace_id)
    except Exception:  # pragma: no cover
        logger.warning("Could not mark %s as failed", document_id)
