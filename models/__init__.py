"""Pydantic models for AI StudyMate."""
from models.document import ChunkRecord, DocumentRecord, ExtractionResult, PageText
from models.response import (
    Definition,
    ExampleItem,
    ExplanationPayload,
    QAResponse,
    SourceRef,
    SummaryPayload,
)
from models.quiz import (
    FlashcardItem,
    FlashcardsPayload,
    QuestionPayload,
    QuizPayload,
    Rubric,
    RubricKeyword,
)

__all__ = [
    "ChunkRecord",
    "DocumentRecord",
    "ExtractionResult",
    "PageText",
    "SourceRef",
    "QAResponse",
    "Definition",
    "ExampleItem",
    "ExplanationPayload",
    "SummaryPayload",
    "RubricKeyword",
    "Rubric",
    "QuestionPayload",
    "QuizPayload",
    "FlashcardItem",
    "FlashcardsPayload",
]
