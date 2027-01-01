"""Central configuration for AI StudyMate.

All runtime values come from the environment (optionally via a .env file at the
project root). See .env.example for the full list of supported variables.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

try:  # optional: cloud deployments have no .env file (secrets come from st.secrets)
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - only when python-dotenv is absent

    def load_dotenv(*_args, **_kwargs) -> bool:  # type: ignore[misc]
        return False

PROJECT_ROOT = Path(__file__).resolve().parent

# Load .env from the project root (does not override real environment variables).
load_dotenv(PROJECT_ROOT / ".env")


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _path_env(name: str, default: Path) -> Path:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def _secret(name: str) -> str:
    """Read a value from Streamlit secrets (cloud deployment), empty if absent.

    Streamlit Community Cloud injects secrets as .streamlit/secrets.toml on the
    host, not as environment variables - so fall back to st.secrets when the
    environment (local .env) has nothing. Never raises.
    """
    try:
        import streamlit as st

        value = st.secrets.get(name, "")
        return str(value).strip()
    except Exception:  # noqa: BLE001 - no secrets file locally, or not in a runtime
        return ""


@dataclass(frozen=True)
class Settings:
    """Immutable application settings."""

    # --- LLM ---
    gemini_api_key: str = ""
    llm_model: str = "gemini-2.5-flash"
    temperature_qa: float = 0.2
    temperature_quiz: float = 0.3
    llm_max_retries: int = 2
    llm_retry_backoff: float = 0.5

    # --- Embeddings / retrieval ---
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = 384
    embedding_batch_size: int = 32
    top_k: int = 5
    top_k_topic: int = 8
    # Proposed similarity gate used as the first abstention check.
    # PRD: "Evidence threshold - calibrate on evaluation set; similarity alone
    # is insufficient" - so this is only gate 1; the LLM grounding rules and
    # citation validation remain the authoritative gates.
    # Calibrated 2026-12-18 on the indexed corpus (calibrate_threshold.py):
    #   relevant questions scored 0.140-0.578, irrelevant 0.015-0.199.
    #   0.12 keeps every relevant question while rejecting all but the one
    #   irrelevant query inside the overlap band (0.081-0.140).
    evidence_min_similarity: float = 0.12

    # --- Chunking / documents ---
    chunk_size: int = 200
    chunk_overlap: int = 40
    max_file_size_mb: int = 20

    # --- Answering ---
    max_answer_words: int = 600

    # --- Quiz ---
    min_quiz_questions: int = 1
    max_quiz_questions: int = 20

    # --- Progress analytics ---
    practice_threshold: float = 70.0
    limited_evidence_min_answers: int = 3

    # --- Storage ---
    chroma_db_path: Path = field(default_factory=lambda: PROJECT_ROOT / "storage" / "chroma_db")
    sqlite_db_path: Path = field(default_factory=lambda: PROJECT_ROOT / "storage" / "studymate.db")
    uploads_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "storage" / "uploads")
    logs_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "storage" / "logs")

    # --- Misc ---
    log_level: str = "INFO"

    @property
    def has_llm_key(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip() or _secret("GEMINI_API_KEY"),
            llm_model=os.getenv("LLM_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
            temperature_qa=_float_env("TEMPERATURE_QA", 0.2),
            temperature_quiz=_float_env("TEMPERATURE_QUIZ", 0.3),
            llm_max_retries=_int_env("LLM_MAX_RETRIES", 2),
            llm_retry_backoff=_float_env("LLM_RETRY_BACKOFF_SECONDS", 0.5),
            embedding_model=os.getenv(
                "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
            ).strip()
            or "sentence-transformers/all-MiniLM-L6-v2",
            embedding_batch_size=_int_env("EMBEDDING_BATCH_SIZE", 32),
            top_k=_int_env("TOP_K", 5),
            top_k_topic=_int_env("TOP_K_TOPIC", 8),
            evidence_min_similarity=_float_env("EVIDENCE_MIN_SIMILARITY", 0.12),
            chunk_size=_int_env("CHUNK_SIZE", 200),
            chunk_overlap=_int_env("CHUNK_OVERLAP", 40),
            max_file_size_mb=_int_env("MAX_FILE_SIZE_MB", 20),
            max_answer_words=_int_env("MAX_ANSWER_WORDS", 600),
            min_quiz_questions=_int_env("MIN_QUIZ_QUESTIONS", 1),
            max_quiz_questions=_int_env("MAX_QUIZ_QUESTIONS", 20),
            practice_threshold=_float_env("PRACTICE_THRESHOLD", 70.0),
            limited_evidence_min_answers=_int_env("LIMITED_EVIDENCE_MIN_ANSWERS", 3),
            chroma_db_path=_path_env("CHROMA_DB_PATH", PROJECT_ROOT / "storage" / "chroma_db"),
            sqlite_db_path=_path_env("SQLITE_DB_PATH", PROJECT_ROOT / "storage" / "studymate.db"),
            uploads_dir=_path_env("UPLOADS_DIR", PROJECT_ROOT / "storage" / "uploads"),
            logs_dir=_path_env("LOGS_DIR", PROJECT_ROOT / "storage" / "logs"),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
        )

    def ensure_dirs(self) -> None:
        for path in (self.chroma_db_path, self.sqlite_db_path.parent, self.uploads_dir, self.logs_dir):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings singleton."""
    settings = Settings.from_env()
    settings.ensure_dirs()
    return settings


def reset_settings_cache() -> None:
    """Clear cached settings (used by tests after changing environment variables)."""
    get_settings.cache_clear()
