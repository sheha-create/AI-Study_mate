"""Pytest fixtures for AI StudyMate.

Storage is isolated from the real app data: environment variables point at a
session temp directory *before* config.py is first imported.
"""
from __future__ import annotations

import hashlib
import os
import re
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

# --- Isolate all persistent storage before config is imported ---------------
_SESSION_TMP = Path(tempfile.mkdtemp(prefix="studymate_tests_"))
os.environ["SQLITE_DB_PATH"] = str(_SESSION_TMP / "studymate.db")
os.environ["CHROMA_DB_PATH"] = str(_SESSION_TMP / "chroma_db")
os.environ["UPLOADS_DIR"] = str(_SESSION_TMP / "uploads")
os.environ["LOGS_DIR"] = str(_SESSION_TMP / "logs")
os.environ["GEMINI_API_KEY"] = ""  # never hit the network during tests

import numpy as np  # noqa: E402
import pytest  # noqa: E402

from config import Settings  # noqa: E402

# ---------------------------------------------------------------------------
# Deterministic fake embedding model (no downloads, no network)
# ---------------------------------------------------------------------------
STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "to", "in", "is", "are", "for", "on",
    "with", "that", "this", "it", "as", "be", "by", "from", "at", "what", "how",
    "why", "when", "who", "which", "do", "does", "can", "you", "your", "my",
}


class FakeEmbeddings:
    """Deterministic bag-of-words embeddings: shared words -> higher cosine.

    Words are mapped to vector slots sequentially, which guarantees no hash
    collisions, so unrelated queries score an exact 0.0 similarity.
    """

    dim = 384

    def __init__(self):
        self._vocab: dict[str, int] = {}
        self._next_slot = 0

    def _slot(self, word: str) -> int:
        slot = self._vocab.get(word)
        if slot is None:
            if self._next_slot < self.dim:
                slot = self._next_slot
                self._next_slot += 1
                self._vocab[word] = slot
            else:  # pragma: no cover - vocabulary overflow fallback
                slot = int(hashlib.md5(word.encode("utf-8")).hexdigest(), 16) % self.dim
        return slot

    def encode(self, texts):
        items = [t for t in texts if t is not None]
        if not items:
            return np.zeros((0, self.dim), dtype=np.float32)
        return np.vstack([self._vector(t) for t in items])

    def encode_one(self, text):
        return self._vector(text)

    def _vector(self, text):
        vector = np.zeros(self.dim, dtype=np.float32)
        for word in re.findall(r"[a-z0-9]+", (text or "").lower()):
            if word in STOPWORDS:
                continue
            vector[self._slot(word)] += 1.0
        norm = float(np.linalg.norm(vector))
        if norm:
            vector /= norm
        return vector


class FakeLLMClient:
    """Scripted LLM: replays queued dicts/exceptions and records every call."""

    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.calls: list[dict] = []

    def generate_json(self, system_prompt, user_prompt, temperature):
        self.calls.append(
            {"system": system_prompt, "user": user_prompt, "temperature": temperature}
        )
        if not self.responses:
            raise RuntimeError("FakeLLM response queue is empty")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        if callable(item):
            return item(system_prompt, user_prompt)
        return item


# ---------------------------------------------------------------------------
# Core fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def app_settings(tmp_path) -> Settings:
    settings = Settings(
        sqlite_db_path=tmp_path / "studymate.db",
        chroma_db_path=tmp_path / "chroma_db",
        uploads_dir=tmp_path / "uploads",
        logs_dir=tmp_path / "logs",
        llm_retry_backoff=0.0,
        llm_max_retries=1,
        evidence_min_similarity=0.30,
    )
    settings.ensure_dirs()
    return settings


@pytest.fixture
def db(app_settings):
    from database import db_connection as db_conn

    db_conn.set_database_path(app_settings.sqlite_db_path)
    db_conn.init_db()
    yield app_settings.sqlite_db_path
    db_conn.set_database_path(None)


@pytest.fixture
def workspace(db) -> dict:
    from database import repository as repo

    return repo.get_or_create_default_workspace()


@pytest.fixture
def fake_embeddings() -> FakeEmbeddings:
    return FakeEmbeddings()


@pytest.fixture
def fake_llm() -> FakeLLMClient:
    return FakeLLMClient()


@pytest.fixture
def llm_service(fake_llm, app_settings):
    from services.llm_service import LLMService

    return LLMService(client=fake_llm, settings=app_settings)


@pytest.fixture
def vector_store(app_settings, db):
    from services.vector_store import VectorStore

    return VectorStore(path=app_settings.chroma_db_path)


@pytest.fixture
def retriever(vector_store, fake_embeddings, app_settings):
    from services.retriever import Retriever

    # Fake bag-of-words scores run lower than the production model, so the
    # fixture uses a slightly lower evidence floor (still > 0 for unrelated).
    return Retriever(
        vector_store=vector_store,
        embedding_service=fake_embeddings,
        top_k=app_settings.top_k,
        min_similarity=0.10,
    )


@pytest.fixture
def rag_service(retriever, llm_service, app_settings):
    from services.rag_service import RAGService

    return RAGService(retriever=retriever, llm=llm_service, settings=app_settings)


@pytest.fixture
def quiz_service(retriever, llm_service, app_settings):
    from services.quiz_service import QuizService

    return QuizService(retriever=retriever, llm=llm_service, settings=app_settings)


@pytest.fixture
def flashcard_service(retriever, llm_service, app_settings):
    from services.flashcard_service import FlashcardService

    return FlashcardService(retriever=retriever, llm=llm_service, settings=app_settings)


@pytest.fixture
def fake_embeddings_service(fake_embeddings):
    """Alias used by ingestion tests."""
    return fake_embeddings


# ---------------------------------------------------------------------------
# Sample documents
# ---------------------------------------------------------------------------
ML_PAGE = (
    "Supervised learning is a machine learning technique where the model is "
    "trained on labelled training data. Each example pairs an input with the "
    "desired output. Classification and regression are two common supervised "
    "tasks. Logistic regression is a supervised algorithm used for classification."
)
DBMS_PAGE = (
    "A database transaction is a logical unit of work that must be atomic, "
    "consistent, isolated and durable (ACID). Atomicity means all statements "
    "in the transaction either fully succeed or fully roll back."
)


@pytest.fixture
def sample_pdf_bytes() -> bytes:
    import fitz

    doc = fitz.open()
    page1 = doc.new_page()
    page1.insert_text((72, 72), ML_PAGE)
    page2 = doc.new_page()
    page2.insert_text((72, 72), DBMS_PAGE)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def second_pdf_bytes() -> bytes:
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "Computer networks use the TCP/IP model. TCP provides reliable, "
        "ordered delivery of bytes, while IP handles addressing and routing "
        "of packets across networks.",
    )
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def blank_pdf_bytes() -> bytes:
    import fitz

    doc = fitz.open()
    doc.new_page()  # no text at all -> "scanned" document
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def encrypted_pdf_path(tmp_path) -> Path:
    import fitz

    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Secret notes.")
    path = tmp_path / "encrypted.pdf"
    doc.save(
        str(path),
        encryption=fitz.PDF_ENCRYPT_AES_256,
        owner_pw="owner-secret",
        user_pw="user-secret",
    )
    doc.close()
    return path


@pytest.fixture
def ingest():
    """Run the full ingestion pipeline with fixture-injected components."""
    from services.ingestion_service import ingest_upload

    def _ingest(workspace_id, data, file_name, settings, store, embedder, progress=None):
        return ingest_upload(
            workspace_id=workspace_id,
            file_name=file_name,
            data=data,
            progress=progress,
            vector_store=store,
            embedding_service=embedder,
            settings=settings,
        )

    return _ingest


@pytest.fixture
def indexed_docs(workspace, sample_pdf_bytes, second_pdf_bytes, app_settings, vector_store, fake_embeddings, ingest):
    """Two indexed documents: ML/DBMS notes and a networking page."""
    first = ingest(
        workspace["workspace_id"], sample_pdf_bytes, "ML_DBMS_Notes.pdf",
        app_settings, vector_store, fake_embeddings,
    )
    second = ingest(
        workspace["workspace_id"], second_pdf_bytes, "Networks.pdf",
        app_settings, vector_store, fake_embeddings,
    )
    return {"ml": first, "networks": second}
