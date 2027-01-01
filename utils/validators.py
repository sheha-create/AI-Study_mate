"""Input validation helpers (PRD sections 2 and 9)."""
from __future__ import annotations

import re
from pathlib import Path

from config import get_settings
from utils import constants
from utils.error_handler import ValidationError

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")
_WORKSPACE_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_QUERY_MAX_CHARS = 2000
_TOPIC_MAX_CHARS = 120


def is_pdf_header(header: bytes) -> bool:
    """True when the first 1024 bytes contain a ``%PDF`` magic marker."""
    return b"%PDF" in header[:1024]


def sanitize_filename(name: str) -> str:
    """Strip directory components and unsafe characters from an upload name."""
    base = Path(name.replace("\\", "/")).name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip(" ._")
    if not cleaned:
        cleaned = "document.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned[:120]


def validate_pdf_upload(name: str, size_bytes: int, header: bytes) -> str:
    """Validate an uploaded file; returns the sanitized file name.

    Raises :class:`ValidationError` with a student-friendly message otherwise.
    """
    settings = get_settings()
    if not name or not name.lower().endswith(".pdf"):
        raise ValidationError(constants.ERROR_MESSAGES["invalid_type"])
    if size_bytes <= 0:
        raise ValidationError(constants.ERROR_MESSAGES["corrupt"])
    if size_bytes > settings.max_file_size_bytes:
        raise ValidationError(
            constants.ERROR_MESSAGES["too_large"].format(max_mb=settings.max_file_size_mb)
        )
    if not is_pdf_header(header):
        raise ValidationError(constants.ERROR_MESSAGES["bad_header"])
    return sanitize_filename(name)


def validate_query(query: str) -> str:
    cleaned = (query or "").strip()
    if not cleaned:
        raise ValidationError(constants.ERROR_MESSAGES["invalid_query"])
    if len(cleaned) > _QUERY_MAX_CHARS:
        raise ValidationError(constants.ERROR_MESSAGES["invalid_query"])
    return cleaned


def validate_topic(topic: str) -> str:
    cleaned = (topic or "").strip()
    if not cleaned or len(cleaned) > _TOPIC_MAX_CHARS:
        raise ValidationError(constants.ERROR_MESSAGES["invalid_topic"])
    return cleaned


def validate_generation_params(topic: str, count: int, question_type: str, difficulty: str) -> tuple:
    """Validate quiz/flashcard generation parameters; returns cleaned values."""
    settings = get_settings()
    clean_topic = validate_topic(topic)
    if not isinstance(count, int) or not (
        settings.min_quiz_questions <= count <= settings.max_quiz_questions
    ):
        raise ValidationError(
            constants.ERROR_MESSAGES["invalid_count"].format(
                min=settings.min_quiz_questions, max=settings.max_quiz_questions
            )
        )
    if question_type not in (
        constants.QUESTION_TYPE_MCQ,
        constants.QUESTION_TYPE_SHORT,
        "mixed",
    ):
        raise ValidationError(constants.ERROR_MESSAGES["invalid_type"])
    if difficulty not in constants.DIFFICULTIES:
        raise ValidationError(constants.ERROR_MESSAGES["invalid_difficulty"])
    return clean_topic, count, question_type, difficulty


def validate_workspace_id(workspace_id: str) -> str:
    if not workspace_id or not _WORKSPACE_RE.match(workspace_id):
        raise ValidationError(constants.ERROR_MESSAGES["unauthorized"])
    return workspace_id


def validate_flashcard_count(count: int) -> int:
    settings = get_settings()
    if not isinstance(count, int) or not (
        settings.min_quiz_questions <= count <= settings.max_quiz_questions
    ):
        raise ValidationError(
            constants.ERROR_MESSAGES["invalid_count"].format(
                min=settings.min_quiz_questions, max=settings.max_quiz_questions
            )
        )
    return count
