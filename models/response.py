"""Response contracts for Q&A, explanations and summaries (PRD section 6)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from utils import constants


class SourceRef(BaseModel):
    """A citation returned by the model; only the chunk_id is trusted.

    file_name and page_number are resolved from stored metadata by the
    citation validator - never taken from model output.
    """

    chunk_id: str = Field(min_length=1, max_length=128)


class QAResponse(BaseModel):
    status: Literal["supported", "insufficient_context"] = constants.STATUS_SUPPORTED
    answer: str = ""
    sources: list[SourceRef] = Field(default_factory=list)

    @field_validator("answer")
    @classmethod
    def _strip_answer(cls, value: str) -> str:
        return (value or "").strip()


class Definition(BaseModel):
    term: str = Field(min_length=1, max_length=200)
    meaning: str = Field(min_length=1, max_length=2000)


class ExampleItem(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(min_length=1, max_length=2000)
    # True when the example was constructed by the model rather than taken
    # verbatim from the source document - the UI labels these distinctly.
    illustrative: bool = True


class ExplanationPayload(BaseModel):
    topic: str = Field(default="", max_length=200)
    simple_explanation: str = Field(min_length=1, max_length=6000)
    definitions: list[Definition] = Field(default_factory=list)
    examples: list[ExampleItem] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)


class SummaryPayload(BaseModel):
    topic: str = Field(default="", max_length=200)
    overview: str = Field(min_length=1, max_length=6000)
    key_concepts: list[str] = Field(default_factory=list)
    definitions: list[Definition] = Field(default_factory=list)
    revision_points: list[str] = Field(default_factory=list)
    examples: list[ExampleItem] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
