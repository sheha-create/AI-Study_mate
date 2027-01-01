"""Sentence-aware chunking that never crosses page boundaries (TRD section 4).

Chunk size and overlap are measured with an embedding-token estimator
(~4 characters per token), matching the configured CHUNK_SIZE / CHUNK_OVERLAP
defaults of 200 / 40.
"""
from __future__ import annotations

import math
import re
from typing import Callable

from models.document import ChunkRecord, PageText

TokenCounter = Callable[[str], int]

_WS_RE = re.compile(r"[ \t]+")
_MULTI_NL_RE = re.compile(r"\n{3,}")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n\n+")


def estimate_tokens(text: str) -> int:
    """Cheap deterministic token estimate (approx. 4 characters per token)."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def make_token_counter(embedding_service=None) -> TokenCounter:
    """Return the best available token counter.

    Prefers the embedding model's real tokenizer when available (as proposed
    in the TRD: "measure with embedding tokenizer"); falls back to the
    character-based estimate so chunking works without loading the model.
    """
    if embedding_service is not None:
        try:
            tokenizer = getattr(embedding_service, "tokenizer", None)
            if tokenizer is not None:
                return lambda text: len(tokenizer.encode(text)) if text else 0
        except Exception:  # pragma: no cover - tokenizer is an optimization only
            pass
    return estimate_tokens


def _normalize(text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = _WS_RE.sub(" ", text)
    text = _MULTI_NL_RE.sub("\n\n", text)
    return text.strip()


def split_sentences(text: str) -> list[str]:
    """Split normalized text into sentences, keeping paragraph breaks out."""
    normalized = _normalize(text)
    if not normalized:
        return []
    parts = _SENTENCE_SPLIT_RE.split(normalized)
    return [p.strip() for p in parts if p and p.strip()]


def _join(parts: list[str]) -> str:
    return " ".join(parts)


def _hard_split(text: str, max_tokens: int, counter: TokenCounter) -> list[str]:
    """Split an oversized sentence into word pieces of at most max_tokens."""
    words = text.split()
    pieces: list[str] = []
    current: list[str] = []
    current_tokens = 0
    for word in words:
        word_tokens = counter(word) + 1  # +1 for the joining space
        if current and current_tokens + word_tokens > max_tokens:
            pieces.append(_join(current))
            current, current_tokens = [], 0
        current.append(word)
        current_tokens += word_tokens
    if current:
        pieces.append(_join(current))
    return pieces or ([text] if text.strip() else [])


def chunk_page_text(
    page_text: str,
    chunk_size: int = 200,
    chunk_overlap: int = 40,
    counter: TokenCounter | None = None,
) -> list[str]:
    """Chunk one page's text into passages of at most ``chunk_size`` tokens.

    Guarantees:
    * every chunk respects ``chunk_size`` (oversized sentences are hard split);
    * consecutive chunks share up to ``chunk_overlap`` tokens of context;
    * no content is lost and chunks are produced in reading order.
    """
    counter = counter or estimate_tokens
    text = _normalize(page_text)
    if not text:
        return []
    if counter(text) <= chunk_size:
        return [text]

    chunk_size = max(int(chunk_size), 8)
    overlap = max(0, min(int(chunk_overlap), chunk_size // 2))
    target = max(chunk_size - overlap, 1)

    sentences = split_sentences(text)
    if not sentences:
        return _hard_split(text, chunk_size, counter)

    chunks: list[str] = []
    previous_batch: list[str] = []
    i = 0
    while i < len(sentences):
        batch: list[str] = []
        while i < len(sentences):
            candidate = batch + [sentences[i]]
            if batch and counter(_join(candidate)) > target:
                break
            batch.append(sentences[i])
            i += 1
            if counter(_join(batch)) >= target:
                break

        if not batch:  # pragma: no cover - first sentence is always accepted
            batch = [sentences[i]]
            i += 1

        if counter(_join(batch)) > chunk_size:
            # Single sentence longer than a full chunk: hard split it.
            chunks.extend(_hard_split(_join(batch), chunk_size, counter))
            previous_batch = []
            continue

        # Prepend overlap taken from the tail of the previous chunk's new content.
        prefix: list[str] = []
        if overlap > 0 and previous_batch:
            tail_tokens = 0
            for sentence in reversed(previous_batch):
                tokens = counter(sentence)
                if prefix and tail_tokens + tokens > overlap:
                    break
                prefix.insert(0, sentence)
                tail_tokens += tokens
            while prefix and counter(_join(prefix + batch)) > chunk_size:
                prefix.pop(0)

        chunks.append(_join(prefix + batch))
        previous_batch = batch

    return chunks


def build_chunks(
    document_id: str,
    workspace_id: str,
    file_name: str,
    pages: list[PageText],
    chunk_size: int = 200,
    chunk_overlap: int = 40,
    counter: TokenCounter | None = None,
) -> list[ChunkRecord]:
    """Chunk every page and attach citation metadata (doc001_page12_chunk03)."""
    records: list[ChunkRecord] = []
    for page in pages:
        for index, text in enumerate(chunk_page_text(page.text, chunk_size, chunk_overlap, counter)):
            records.append(
                ChunkRecord(
                    chunk_id=ChunkRecord.make_id(document_id, page.page_number, index),
                    document_id=document_id,
                    workspace_id=workspace_id,
                    file_name=file_name,
                    page_number=page.page_number,
                    chunk_index=index,
                    text=text,
                )
            )
    return records
