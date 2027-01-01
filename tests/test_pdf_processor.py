"""TC-01 to TC-06: PDF validation, extraction, metadata, indexing, duplicates."""
from __future__ import annotations

import pytest

from services import pdf_processor
from utils import constants
from utils.error_handler import PDFProcessingError, ValidationError


def test_tc01_valid_pdf_is_ingested_and_searchable(
    workspace, sample_pdf_bytes, app_settings, vector_store, fake_embeddings, ingest
):
    record = ingest(
        workspace["workspace_id"], sample_pdf_bytes, "ML_Notes.pdf",
        app_settings, vector_store, fake_embeddings,
    )
    assert record.status == constants.DOC_STATUS_INDEXED
    assert record.total_pages == 2
    assert record.file_name == "ML_Notes.pdf"

    # Original bytes are preserved on disk for deletion bookkeeping.
    saved = list(app_settings.uploads_dir.glob(f"{record.document_id}_*"))
    assert saved and saved[0].read_bytes() == sample_pdf_bytes

    # Vectors exist for the document.
    assert vector_store.count_document(record.document_id, workspace["workspace_id"]) > 0


def test_tc02_non_pdf_extension_rejected():
    with pytest.raises(ValidationError) as excinfo:
        pdf_processor.validate_upload("notes.txt", b"hello world")
    assert excinfo.value.user_message == constants.ERROR_MESSAGES["invalid_type"]


def test_tc02_bad_magic_header_rejected():
    with pytest.raises(ValidationError) as excinfo:
        pdf_processor.validate_upload("fake.pdf", b"NOT_A_PDF_JUST_TEXT" * 50)
    assert excinfo.value.user_message == constants.ERROR_MESSAGES["bad_header"]


def test_tc02_oversized_file_rejected(app_settings):
    payload = b"%PDF-1.4" + b"0" * (app_settings.max_file_size_bytes + 10)
    with pytest.raises(ValidationError) as excinfo:
        pdf_processor.validate_upload("big.pdf", payload)
    assert str(app_settings.max_file_size_mb) in excinfo.value.user_message


def test_tc02_empty_file_rejected():
    with pytest.raises(ValidationError):
        pdf_processor.validate_upload("empty.pdf", b"")


def test_tc03_corrupt_pdf_rejected():
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "corrupt.pdf"
        path.write_bytes(b"%PDF-1.4\nthis is not a real PDF body")
        with pytest.raises(PDFProcessingError):
            pdf_processor.extract_pdf_text(path)


def test_tc03_encrypted_pdf_rejected(encrypted_pdf_path):
    with pytest.raises(PDFProcessingError) as excinfo:
        pdf_processor.extract_pdf_text(encrypted_pdf_path)
    assert excinfo.value.user_message == constants.ERROR_MESSAGES["encrypted"]


def test_tc03_blank_pdf_fails_cleanly(
    workspace, blank_pdf_bytes, app_settings, vector_store, fake_embeddings, ingest
):
    from database import repository as repo

    with pytest.raises(PDFProcessingError) as excinfo:
        ingest(
            workspace["workspace_id"], blank_pdf_bytes, "scan.pdf",
            app_settings, vector_store, fake_embeddings,
        )
    assert excinfo.value.user_message == constants.ERROR_MESSAGES["empty_text"]

    # Failure is recorded and no partial artifacts remain.
    docs = repo.list_documents(workspace["workspace_id"])
    assert docs and docs[0]["status"] == constants.DOC_STATUS_FAILED
    assert not list(app_settings.uploads_dir.glob("doc*_scan.pdf"))
    assert vector_store.count_document(docs[0]["document_id"], workspace["workspace_id"]) == 0


def test_tc04_page_metadata_is_preserved(
    workspace, sample_pdf_bytes, app_settings, vector_store, fake_embeddings, ingest
):
    from database import repository as repo

    record = ingest(
        workspace["workspace_id"], sample_pdf_bytes, "Notes.pdf",
        app_settings, vector_store, fake_embeddings,
    )
    docs = repo.list_documents(workspace["workspace_id"])
    assert docs[0]["total_pages"] == 2
    assert docs[0]["file_name"] == "Notes.pdf"
    assert docs[0]["file_hash"] == pdf_processor.compute_file_hash(sample_pdf_bytes)

    # Extraction keeps one-based page numbers.
    saved = list(app_settings.uploads_dir.glob(f"{record.document_id}_*"))[0]
    extraction = pdf_processor.extract_pdf_text(saved)
    assert [p.page_number for p in extraction.pages] == [1, 2]
    assert "Supervised learning" in extraction.pages[0].text


def test_tc05_chunks_and_vectors_created_with_ids(
    workspace, sample_pdf_bytes, app_settings, vector_store, fake_embeddings, ingest
):
    record = ingest(
        workspace["workspace_id"], sample_pdf_bytes, "Notes.pdf",
        app_settings, vector_store, fake_embeddings,
    )
    count = vector_store.count_document(record.document_id, workspace["workspace_id"])
    assert count >= 2  # at least one chunk per page

    results = vector_store.query(
        embedding=fake_embeddings.encode_one("supervised learning labelled data"),
        workspace_id=workspace["workspace_id"],
        top_k=10,
    )
    assert results
    chunk_ids = {r["chunk_id"] for r in results}
    assert any("_page1_" in cid for cid in chunk_ids)
    assert all(r["file_name"] == "Notes.pdf" for r in results)
    assert all(r["page_number"] in (1, 2) for r in results)
    assert all(r["workspace_id"] == workspace["workspace_id"] for r in results)


def test_tc06_duplicate_upload_is_blocked(
    workspace, sample_pdf_bytes, app_settings, vector_store, fake_embeddings, ingest
):
    from database import repository as repo

    first = ingest(
        workspace["workspace_id"], sample_pdf_bytes, "Notes.pdf",
        app_settings, vector_store, fake_embeddings,
    )
    count_before = vector_store.count_document(
        first.document_id, workspace["workspace_id"]
    )
    with pytest.raises(ValidationError) as excinfo:
        ingest(
            workspace["workspace_id"], sample_pdf_bytes, "Notes_copy.pdf",
            app_settings, vector_store, fake_embeddings,
        )
    assert excinfo.value.user_message == constants.ERROR_MESSAGES["duplicate"]

    docs = repo.list_documents(workspace["workspace_id"])
    assert len(docs) == 1
    # Vectors were not double-indexed.
    assert (
        vector_store.count_document(first.document_id, workspace["workspace_id"])
        == count_before
    )
    assert len(list(app_settings.uploads_dir.glob("doc*"))) == 1


def test_failed_upload_can_be_retried(
    workspace, blank_pdf_bytes, sample_pdf_bytes, app_settings, vector_store, fake_embeddings, ingest
):
    """A failed row with the same hash does not block a corrected re-upload."""
    from database import repository as repo

    with pytest.raises(PDFProcessingError):
        ingest(
            workspace["workspace_id"], blank_pdf_bytes, "notes.pdf",
            app_settings, vector_store, fake_embeddings,
        )
    # Different bytes, same name: should succeed as a new document.
    record = ingest(
        workspace["workspace_id"], sample_pdf_bytes, "notes.pdf",
        app_settings, vector_store, fake_embeddings,
    )
    assert record.status == constants.DOC_STATUS_INDEXED
    assert len(repo.list_documents(workspace["workspace_id"])) == 2
