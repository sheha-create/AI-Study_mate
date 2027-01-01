"""Chunking rules: size limits, overlap, page boundaries and ID format."""
from __future__ import annotations

from models.document import PageText
from services.text_chunker import build_chunks, chunk_page_text, estimate_tokens

LONG_TEXT = " ".join(
    f"Sentence number {i} explains topic {i} with useful details for revision."
    for i in range(1, 61)
)


def test_every_chunk_respects_max_size():
    chunks = chunk_page_text(LONG_TEXT, chunk_size=60, chunk_overlap=12)
    assert len(chunks) > 3
    for chunk in chunks:
        assert estimate_tokens(chunk) <= 60


def test_consecutive_chunks_share_overlap():
    chunks = chunk_page_text(LONG_TEXT, chunk_size=60, chunk_overlap=12)
    for earlier, later in zip(chunks, chunks[1:]):
        probe = later[:40]
        assert probe in earlier, "next chunk must start with overlap from previous"


def test_no_content_is_lost():
    chunks = chunk_page_text(LONG_TEXT, chunk_size=60, chunk_overlap=12)
    joined = " ".join(chunks)
    for word in set(LONG_TEXT.split()):
        assert word in joined


def test_short_page_is_single_chunk():
    text = "One short sentence about databases."
    assert chunk_page_text(text, 200, 40) == [text]


def test_empty_page_returns_no_chunks():
    assert chunk_page_text("", 200, 40) == []
    assert chunk_page_text("   \n\n  ", 200, 40) == []


def test_oversized_single_sentence_is_hard_split():
    monster = "word " * 500  # one "sentence" far beyond the chunk size
    chunks = chunk_page_text(monster.strip(), chunk_size=50, chunk_overlap=10)
    assert len(chunks) > 3
    for chunk in chunks:
        assert estimate_tokens(chunk) <= 50


def test_paragraph_breaks_are_preserved_as_boundaries():
    text = "First paragraph about indexing.\n\nSecond paragraph about retrieval.\n\nThird one."
    chunks = chunk_page_text(text, 8, 0)
    assert chunks  # split happens, but every paragraph survives
    joined = " ".join(chunks)
    assert "First paragraph" in joined and "Third one" in joined


def test_build_chunks_id_format_and_page_isolation():
    pages = [
        PageText(page_number=1, text=LONG_TEXT),
        PageText(page_number=12, text="A different page about transactions."),
    ]
    records = build_chunks(
        document_id="doc001",
        workspace_id="workspace001",
        file_name="Machine_Learning.pdf",
        pages=pages,
        chunk_size=60,
        chunk_overlap=12,
    )
    # PRD example format: doc001_page12_chunk03
    assert records[0].chunk_id == "doc001_page1_chunk00"
    page12_ids = [r.chunk_id for r in records if r.page_number == 12]
    assert page12_ids and all(cid.startswith("doc001_page12_chunk") for cid in page12_ids)

    for record in records:
        assert record.file_name == "Machine_Learning.pdf"
        assert record.workspace_id == "workspace001"
        if record.page_number == 12:
            assert "transactions" in record.text
            assert "Sentence number" not in record.text
        else:
            assert "Sentence number" in record.text
