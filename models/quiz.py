"""Quiz and flashcard contracts (PRD section 6)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from utils import constants


class RubricKeyword(BaseModel):
    """One rubric row: any listed keyword variant in the answer earns the marks."""

    keywords: list[str] = Field(min_length=1)
    marks: float = Field(gt=0)

    @field_validator("keywords")
    @classmethod
    def _clean(cls, values: list[str]) -> list[str]:
        cleaned = [v.strip() for v in values if v and v.strip()]
        if not cleaned:
            raise ValueError("rubric keyword entry needs at least one keyword")
        return cleaned


class Rubric(BaseModel):
    """Explicit short-answer rubric with bounded marks."""

    expected_answer: str = Field(min_length=1, max_length=3000)
    keywords: list[RubricKeyword] = Field(default_factory=list)


class QuestionPayload(BaseModel):
    """A single generated question exactly as specified in PRD section 6."""

    id: str = Field(min_length=1, max_length=64)
    topic: str = Field(min_length=1, max_length=200)
    type: Literal["mcq", "short_answer"]
    text: str = Field(min_length=1, max_length=3000)
    options: Optional[list[str]] = None
    correct_option: Optional[int] = None
    expected_answer: Optional[str] = None
    rubric: Optional[Rubric] = None
    explanation: str = Field(default="", max_length=3000)
    max_marks: float = Field(default=1, gt=0, le=100)
    source_ids: list[str] = Field(default_factory=list)

    @field_validator("options")
    @classmethod
    def _clean_options(cls, values: Optional[list[str]]) -> Optional[list[str]]:
        if values is None:
            return None
        return [v.strip() for v in values]

    @model_validator(mode="after")
    def _check_shape(self) -> "QuestionPayload":
        if self.type == constants.QUESTION_TYPE_MCQ:
            if not self.options or len(self.options) != 4:
                raise ValueError("MCQ questions must have exactly four options")
            if len(set(self.options)) != 4:
                raise ValueError("MCQ options must be four distinct values")
            if any(not option for option in self.options):
                raise ValueError("MCQ options must be non-empty")
            if self.correct_option is None or not (0 <= self.correct_option <= 3):
                raise ValueError("MCQ questions need correct_option between 0 and 3")
        else:  # short_answer
            if not (self.expected_answer or "").strip():
                raise ValueError("Short-answer questions need an expected_answer")
            if self.rubric is None or not self.rubric.keywords:
                raise ValueError("Short-answer questions need a rubric with keywords")
        return self


class QuizPayload(BaseModel):
    quiz_title: str = Field(min_length=1, max_length=300)
    # Empty is allowed: it is the model's way of saying "no valid question
    # in the evidence", which the service turns into abstention (FR-06).
    questions: list[QuestionPayload] = Field(default_factory=list)

    @field_validator("questions")
    @classmethod
    def _unique_ids(cls, questions: list[QuestionPayload]) -> list[QuestionPayload]:
        ids = [q.id for q in questions]
        if len(set(ids)) != len(ids):
            raise ValueError("question ids must be unique within a quiz")
        return questions


class FlashcardItem(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    topic: str = Field(min_length=1, max_length=200)
    front: str = Field(min_length=1, max_length=1000)
    back: str = Field(min_length=1, max_length=3000)
    source_ids: list[str] = Field(default_factory=list)

    @field_validator("front", "back")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class FlashcardsPayload(BaseModel):
    # Empty is allowed: it is the model's way of saying "no valid card
    # in the evidence", which the service turns into abstention (FR-06).
    flashcards: list[FlashcardItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_fronts(self) -> "FlashcardsPayload":
        normalized = [c.front.lower() for c in self.flashcards]
        if len(set(normalized)) != len(normalized):
            raise ValueError("flashcard fronts must be unique (no duplicates)")
        return self
