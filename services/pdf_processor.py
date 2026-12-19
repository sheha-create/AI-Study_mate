"""PDF validation, hashing and page-level text extraction (PyMuPDF).

Implements FR-01: validate readability, extract page text, preserve filename
and page, detect duplicates by content hash.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import fitz  # PyMuPDF

from models.document import ExtractionResult, PageText
from utils import constants
from utils.error_handler import PDFProcessingError
from utils.logger import get_logger
from utils.validators import sanitize_filename, validate_pdf_upload

logger = get_logger("pdf_processor")


def compute_file_hash(data: bytes) -> str:
    """SHA-256 of the raw upload bytes - used for duplicate detection."""
    return hashlib.sha256(data).hexdigest()


def save_upload(data: bytes, directory: Path, document_id: str, file_name: str) -> Path:
    """Persist upload bytes under storage/uploads/<docid>_<name> (atomic)."""
    directory.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_filename(file_name)
    target = directory / f"{document_id}_{safe_name}"
    tmp = target.with_suffix(target.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(target)
    return target


def validate_upload(name: str, data: bytes) -> str:
    """Validate type, size and magic header; returns the sanitized name."""
    header = data[:1024] if data else b""
    return validate_pdf_upload(name, len(data), header)


def extract_pdf_text(path: Path) -> ExtractionResult:
    """Extract text for every page of a PDF (one-based page numbers).

    Raises :class:`PDFProcessingError` for unreadable, encrypted or
    page-less documents (PRD section 9 error handling).
    """
    try:
        doc = fitz.open(str(path))
    except Exception as exc:  # fitz raises several types for corrupt files
        logger.warning("Cannot open PDF %s: %s", path.name, exc)
        raise PDFProcessingError(constants.ERROR_MESSAGES["corrupt"], cause=exc) from exc

    try:
        if doc.needs_pass:
            raise PDFProcessingError(constants.ERROR_MESSAGES["encrypted"])
        page_count = doc.page_count
        if page_count == 0:
            raise PDFProcessingError(constants.ERROR_MESSAGES["no_pages"])

        pages: list[PageText] = []
        empty_pages: list[int] = []
        for index in range(page_count):
            raw = doc.load_page(index).get_text("text") or ""
            text = _normalize_page_text(raw)
            page_number = index + 1  # one-based PDF page numbers (PRD)
            pages.append(PageText(page_number=page_number, text=text))
            if not text:
                empty_pages.append(page_number)
    finally:
        doc.close()

    total_chars = sum(len(p.text) for p in pages)
    warnings: list[str] = []
    if empty_pages:
        if len(empty_pages) == page_count:
            warnings.append(constants.ERROR_MESSAGES["empty_text"])
        else:
            warnings.append(
                f"{len(empty_pages)} page(s) contained no extractable text "
                f"(pages {', '.join(str(p) for p in empty_pages[:10])}"
                f"{'...' if len(empty_pages) > 10 else ''})."
            )
    return ExtractionResult(
        pages=pages, total_pages=page_count, has_text=total_chars > 0, warnings=warnings
    )


def _normalize_page_text(raw: str) -> str:
    """Normalize extraction artefacts without losing content."""
    text = raw.replace("\r\n", "\n").replace("\x00", " ")
    # Collapse hard hyphenation at line ends: "inter-\nnationally" -> "internationally"
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    # Collapse runs of spaces/tabs, keep paragraph breaks.
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
