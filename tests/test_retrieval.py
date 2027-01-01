"""TC-07, TC-28: retrieval relevance, document scoping and workspace isolation."""
from __future__ import annotations

from database import repository as repo


def test_related_query_retrieves_relevant_passages(indexed_docs, retriever, workspace):
    passages = retriever.retrieve(
        "What is supervised learning?", workspace["workspace_id"]
    )
    assert passages, "related query must retrieve evidence"
    top = passages[0]
    assert top.file_name == "ML_DBMS_Notes.pdf"
    assert top.page_number == 1
    assert top.score >= 0.10
    assert top.chunk_id.startswith("doc")


def test_unrelated_query_returns_no_passages(indexed_docs, retriever, workspace):
    passages = retriever.retrieve(
        "Who painted the Mona Lisa in Italy?", workspace["workspace_id"]
    )
    assert passages == []


def test_document_scope_limits_retrieval(indexed_docs, retriever, workspace):
    networks_id = indexed_docs["networks"].document_id
    ml_id = indexed_docs["ml"].document_id

    # Networking content exists only when its document is in scope.
    assert retriever.retrieve(
        "TCP IP reliable packet routing", workspace["workspace_id"],
        document_ids=[networks_id],
    )
    assert not retriever.retrieve(
        "TCP IP reliable packet routing", workspace["workspace_id"],
        document_ids=[ml_id],
    )


def test_top_k_bounds_result_count(indexed_docs, retriever, workspace):
    passages = retriever.retrieve(
        "machine learning supervised classification regression",
        workspace["workspace_id"],
        top_k=1,
    )
    assert len(passages) <= 1


def test_evidence_threshold_filters_weak_matches(indexed_docs, workspace, vector_store, fake_embeddings):
    from services.retriever import Retriever

    strict = Retriever(
        vector_store=vector_store,
        embedding_service=fake_embeddings,
        min_similarity=0.99,  # nothing can pass this
    )
    assert strict.retrieve("supervised learning", workspace["workspace_id"]) == []


def test_workspace_isolation_blocks_foreign_results(
    retriever, workspace, sample_pdf_bytes, second_pdf_bytes,
    app_settings, vector_store, fake_embeddings, ingest, db,
):
    """A workspace can only retrieve its own documents (TC-28)."""
    # Index only the ML/DBMS notes into our workspace (no networking content).
    ingest(
        workspace["workspace_id"], sample_pdf_bytes, "ML_DBMS_Notes.pdf",
        app_settings, vector_store, fake_embeddings,
    )

    other = repo.create_workspace("Other Student")
    # Give the second workspace networking content only.
    ingest(
        other["workspace_id"], second_pdf_bytes, "Other_Networks.pdf",
        app_settings, vector_store, fake_embeddings,
    )

    # Our workspace has ML content, not networking.
    assert retriever.retrieve(
        "TCP IP reliable packet routing", workspace["workspace_id"]
    ) == []
    # The other workspace retrieves its own document.
    foreign = retriever.retrieve(
        "TCP IP reliable packet routing", other["workspace_id"]
    )
    assert foreign and all(p.file_name == "Other_Networks.pdf" for p in foreign)

    # And our ML content is invisible to them.
    assert retriever.retrieve(
        "supervised learning labelled training", other["workspace_id"]
    ) == []
