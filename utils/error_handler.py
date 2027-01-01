"""Error types and user-friendly error handling for AI StudyMate.

Design rules (PRD section 9):
* never expose secrets (API keys, connection strings, raw stack traces);
* always return an actionable, student-friendly message;
* log the full detail for developers.
"""
from __future__ import annotations

from utils.logger import get_logger

logger = get_logger("errors")


class StudyMateError(Exception):
    """Base class for expected application errors."""

    code = "error"
    default_message = "Something went wrong. Please try again."

    def __init__(self, message: str | None = None, *, cause: Exception | None = None):
        self.user_message = message or self.default_message
        super().__init__(self.user_message)
        self.cause = cause


class ValidationError(StudyMateError):
    code = "validation"


class PDFProcessingError(StudyMateError):
    code = "pdf"


class EmbeddingError(StudyMateError):
    code = "embedding"


class RetrievalError(StudyMateError):
    code = "retrieval"


class LLMError(StudyMateError):
    code = "llm"


class CitationError(StudyMateError):
    code = "citation"


class DatabaseError(StudyMateError):
    code = "database"


class ConfigurationError(StudyMateError):
    code = "config"


class InsufficientEvidenceError(StudyMateError):
    """Raised when retrieved material cannot support the learning request.

    The message is the exact fallback sentence required by the PRD.
    """

    code = "insufficient_evidence"

    def __init__(self, message: str | None = None, *, cause: Exception | None = None):
        from utils import constants

        super().__init__(message or constants.FALLBACK_RESPONSE, cause=cause)


def friendly_error(exc: BaseException) -> str:
    """Convert any exception into a safe, user-facing message.

    Expected :class:`StudyMateError` instances carry their own message;
    anything else becomes a generic message so that internals (paths,
    SQL, API keys) never leak into the UI.
    """
    if isinstance(exc, StudyMateError):
        logger.error("%s: %s", exc.code, exc.user_message, exc_info=exc.cause or exc)
        return exc.user_message
    logger.exception("Unhandled error: %s", type(exc).__name__)
    return (
        "An unexpected error occurred while processing your request. "
        "Please try again; if the problem persists, check the logs in storage/logs."
    )
