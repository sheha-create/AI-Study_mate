"""Citation validation and grounding enforcement (FR-06).

Rules enforced here:
* a source is only valid when its chunk ID exists in the retrieved evidence;
* file name and page are resolved from stored metadata - never from the model;
* a "supported" answer without any verifiable source is downgraded to the
  canonical insufficient-evidence response (no uncited factual claims).
"""
from __future__ import annotations

from dataclasses import dataclass

from models.response import QAResponse, SourceRef
from utils import constants
from utils.logger import get_logger

logger = get_logger("citation_validator")


@dataclass(frozen=True)
class ResolvedSource:
    """A citation resolved against stored chunk metadata."""

    chunk_id: str
    file_name: str
    page_number: int

    @property
    def label(self) -> str:
        return f"{self.file_name}, p. {self.page_number}"


def invalid_source_ids(response: QAResponse, passages) -> list[str]:
    """Chunk IDs cited by the model that were not part of the retrieved evidence."""
    valid = {p.chunk_id for p in passages}
    return [s.chunk_id for s in response.sources if s.chunk_id not in valid]


def resolve_sources(source_ids, passages) -> tuple[list[ResolvedSource], list[str]]:
    """Resolve cited chunk IDs to filename/page; split valid vs fabricated IDs."""
    by_id = {p.chunk_id: p for p in passages}
    resolved: list[ResolvedSource] = []
    invalid: list[str] = []
    seen: set[str] = set()
    for chunk_id in source_ids:
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        passage = by_id.get(chunk_id)
        if passage is None:
            invalid.append(chunk_id)
            continue
        resolved.append(
            ResolvedSource(
                chunk_id=chunk_id,
                file_name=passage.file_name,
                page_number=passage.page_number,
            )
        )
    return resolved, invalid


def validate_response(
    response: QAResponse, passages
) -> tuple[QAResponse, list[ResolvedSource], list[str]]:
    """Apply citation rules to a model response.

    Returns ``(final_response, resolved_sources, invalid_ids)``. The returned
    response always satisfies FR-06: supported answers carry only valid,
    metadata-resolved citations; everything else uses the canonical fallback.
    """
    if response.status != constants.STATUS_SUPPORTED:
        return (
            QAResponse(
                status=constants.STATUS_INSUFFICIENT_CONTEXT,
                answer=constants.FALLBACK_RESPONSE,
                sources=[],
            ),
            [],
            [],
        )

    resolved, invalid = resolve_sources([s.chunk_id for s in response.sources], passages)
    if invalid:
        logger.warning("Model cited unknown chunk ids: %s", ", ".join(invalid))

    answer = (response.answer or "").strip()
    if not answer or not resolved:
        # Unsupported claim: no verifiable evidence behind it.
        return (
            QAResponse(
                status=constants.STATUS_INSUFFICIENT_CONTEXT,
                answer=constants.FALLBACK_RESPONSE,
                sources=[],
            ),
            resolved,
            invalid,
        )

    return (
        QAResponse(
            status=constants.STATUS_SUPPORTED,
            answer=answer,
            sources=[SourceRef(chunk_id=r.chunk_id) for r in resolved],
        ),
        resolved,
        invalid,
    )


def strip_unresolved_source_ids(source_ids: list[str], passages) -> list[str]:
    """Keep only chunk IDs that exist in the retrieved evidence."""
    valid = {p.chunk_id for p in passages}
    cleaned = [sid for sid in source_ids if sid in valid]
    dropped = [sid for sid in source_ids if sid not in valid]
    if dropped:
        logger.warning("Dropped unknown source ids: %s", ", ".join(dropped))
    return cleaned
