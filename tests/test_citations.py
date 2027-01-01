"""Citation validation rules (FR-06): membership, metadata resolution, abstention."""
from __future__ import annotations

from models.response import QAResponse, SourceRef
from services.citation_validator import (
    ResolvedSource,
    invalid_source_ids,
    resolve_sources,
    strip_unresolved_source_ids,
    validate_response,
)
from utils import constants


class _Passage:
    def __init__(self, chunk_id, file_name="Notes.pdf", page_number=3):
        self.chunk_id = chunk_id
        self.file_name = file_name
        self.page_number = page_number


PASSAGES = [
    _Passage("doc001_page1_chunk00", "ML_Notes.pdf", 1),
    _Passage("doc001_page2_chunk00", "ML_Notes.pdf", 2),
]


def test_resolve_sources_splits_valid_and_fabricated():
    resolved, invalid = resolve_sources(
        ["doc001_page1_chunk00", "ghost_chunk", "doc001_page2_chunk00"], PASSAGES
    )
    assert [r.chunk_id for r in resolved] == [
        "doc001_page1_chunk00",
        "doc001_page2_chunk00",
    ]
    assert resolved[0].file_name == "ML_Notes.pdf"
    assert resolved[0].page_number == 1
    assert invalid == ["ghost_chunk"]


def test_resolve_sources_deduplicates_ids():
    resolved, invalid = resolve_sources(
        ["doc001_page1_chunk00", "doc001_page1_chunk00"], PASSAGES
    )
    assert len(resolved) == 1
    assert invalid == []


def test_resolved_source_label_format():
    source = ResolvedSource("doc001_page1_chunk00", "ML_Notes.pdf", 12)
    assert source.label == "ML_Notes.pdf, p. 12"


def test_invalid_source_ids_helper():
    response = QAResponse(
        status=constants.STATUS_SUPPORTED,
        answer="Answer",
        sources=[SourceRef(chunk_id="doc001_page1_chunk00"), SourceRef(chunk_id="nope")],
    )
    assert invalid_source_ids(response, PASSAGES) == ["nope"]


def test_unsupported_response_becomes_canonical_fallback():
    response = QAResponse(
        status=constants.STATUS_INSUFFICIENT_CONTEXT,
        answer="The model's own wording.",
        sources=[SourceRef(chunk_id="doc001_page1_chunk00")],
    )
    final, resolved, invalid = validate_response(response, PASSAGES)
    assert final.status == constants.STATUS_INSUFFICIENT_CONTEXT
    assert final.answer == constants.FALLBACK_RESPONSE
    assert final.sources == []
    assert resolved == [] and invalid == []


def test_supported_without_sources_downgrades():
    response = QAResponse(
        status=constants.STATUS_SUPPORTED, answer="Unsupported claim.", sources=[]
    )
    final, _, _ = validate_response(response, PASSAGES)
    assert final.status == constants.STATUS_INSUFFICIENT_CONTEXT
    assert final.answer == constants.FALLBACK_RESPONSE


def test_supported_with_empty_answer_downgrades():
    response = QAResponse(
        status=constants.STATUS_SUPPORTED,
        answer="   ",
        sources=[SourceRef(chunk_id="doc001_page1_chunk00")],
    )
    final, _, _ = validate_response(response, PASSAGES)
    assert final.status == constants.STATUS_INSUFFICIENT_CONTEXT


def test_mixed_sources_keep_only_verified_ones():
    response = QAResponse(
        status=constants.STATUS_SUPPORTED,
        answer="Grounded answer.",
        sources=[
            SourceRef(chunk_id="doc001_page1_chunk00"),
            SourceRef(chunk_id="fabricated_chunk"),
        ],
    )
    final, resolved, invalid = validate_response(response, PASSAGES)
    assert final.status == constants.STATUS_SUPPORTED
    assert [s.chunk_id for s in final.sources] == ["doc001_page1_chunk00"]
    assert invalid == ["fabricated_chunk"]
    # Resolved metadata comes from the passage, not the model.
    assert final.sources[0].chunk_id == "doc001_page1_chunk00"


def test_strip_unresolved_source_ids():
    kept = strip_unresolved_source_ids(
        ["doc001_page2_chunk00", "bad", "doc001_page1_chunk00"], PASSAGES
    )
    assert kept == ["doc001_page2_chunk00", "doc001_page1_chunk00"]


def test_vector_store_get_by_ids_scopes_to_workspace(
    indexed_docs, retriever, vector_store, workspace
):
    from database import repository as repo

    passages = retriever.retrieve("supervised learning", workspace["workspace_id"])
    chunk_id = passages[0].chunk_id

    rows = vector_store.get_by_ids([chunk_id, chunk_id, "missing_id"], workspace["workspace_id"])
    assert len(rows) == 1
    assert rows[0]["chunk_id"] == chunk_id
    assert rows[0]["file_name"] == "ML_DBMS_Notes.pdf"
    assert rows[0]["page_number"] == 1

    other = repo.create_workspace("Other")
    assert vector_store.get_by_ids([chunk_id], other["workspace_id"]) == []


def test_resolve_citations_resolves_live_and_deleted_sources(
    indexed_docs, retriever, vector_store, workspace, monkeypatch
):
    from utils import ui_helpers

    monkeypatch.setattr(ui_helpers, "resolve_citations", ui_helpers.resolve_citations)
    import services.vector_store as vs_mod

    monkeypatch.setattr(vs_mod, "get_vector_store", lambda: vector_store)

    passages = retriever.retrieve("supervised learning", workspace["workspace_id"])
    live_id = passages[0].chunk_id
    resolved = ui_helpers.resolve_citations(
        [live_id, "doc999_page7_chunk02"], workspace["workspace_id"]
    )
    assert len(resolved) == 2
    assert resolved[0].file_name == "ML_DBMS_Notes.pdf"
    assert resolved[0].page_number == 1
    assert resolved[1].file_name == "Deleted document"
    assert resolved[1].page_number == 7
