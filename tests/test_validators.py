"""Input validation helpers (supporting FR and security requirements)."""
from __future__ import annotations

import pytest

from utils import constants
from utils.error_handler import ValidationError
from utils.validators import (
    is_pdf_header,
    sanitize_filename,
    validate_flashcard_count,
    validate_generation_params,
    validate_pdf_upload,
    validate_query,
    validate_topic,
    validate_workspace_id,
)


def test_pdf_header_detection():
    assert is_pdf_header(b"%PDF-1.7 rest")
    assert is_pdf_header(b"\xef\xbb\xbf%PDF-1.4")  # BOM tolerated
    assert not is_pdf_header(b"PK\x03\x04 zip archive")


def test_sanitize_filename_strips_path_traversal():
    assert sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_filename("..\\..\\windows\\system32\\evil.pdf") == "evil.pdf"
    assert sanitize_filename("weird name $#@!.pdf") == "weird name _.pdf"


def test_sanitize_filename_appends_pdf_extension():
    assert sanitize_filename("notes") == "notes.pdf"
    assert sanitize_filename("report.txt") == "report.txt.pdf"


def test_validate_pdf_upload_combines_checks():
    assert validate_pdf_upload("notes.pdf", 100, b"%PDF-1.4") == "notes.pdf"
    with pytest.raises(ValidationError):
        validate_pdf_upload("notes.docx", 100, b"%PDF")
    with pytest.raises(ValidationError):
        validate_pdf_upload("notes.pdf", 5_000_000_000, b"%PDF")


def test_validate_query_limits():
    assert validate_query("  What is ACID?  ") == "What is ACID?"
    with pytest.raises(ValidationError):
        validate_query("   ")
    with pytest.raises(ValidationError):
        validate_query("x" * 2001)


def test_validate_topic_limits():
    assert validate_topic(" Transactions ") == "Transactions"
    with pytest.raises(ValidationError):
        validate_topic("")
    with pytest.raises(ValidationError):
        validate_topic("t" * 121)


def test_validate_generation_params_accepts_valid_values():
    topic, count, qtype, difficulty = validate_generation_params(
        "Databases", 5, constants.QUESTION_TYPE_MCQ, "medium"
    )
    assert (topic, count, qtype, difficulty) == ("Databases", 5, "mcq", "medium")


def test_validate_generation_params_rejects_bad_values():
    with pytest.raises(ValidationError):
        validate_generation_params("Databases", 0, "mcq", "medium")
    with pytest.raises(ValidationError):
        validate_generation_params("Databases", 999, "mcq", "medium")
    with pytest.raises(ValidationError):
        validate_generation_params("Databases", 5, "essay", "medium")
    with pytest.raises(ValidationError):
        validate_generation_params("Databases", 5, "mcq", "impossible")


def test_flashcard_count_validation():
    assert validate_flashcard_count(8) == 8
    with pytest.raises(ValidationError):
        validate_flashcard_count(0)


def test_workspace_id_validation():
    assert validate_workspace_id("workspace001") == "workspace001"
    with pytest.raises(ValidationError) as excinfo:
        validate_workspace_id("workspace001; DROP TABLE documents;--")
    assert excinfo.value.user_message == constants.ERROR_MESSAGES["unauthorized"]
    with pytest.raises(ValidationError):
        validate_workspace_id("")
