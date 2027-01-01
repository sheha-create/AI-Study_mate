"""Persistent vector storage on ChromaDB (TRD section 4).

One collection holds every workspace's chunks; each record carries
workspace/document metadata so all queries can be scoped to a workspace
(PRD section 9 - authorized workspace isolation).
"""
from __future__ import annotations

from functools import lru_cache
from typing import Iterable, Sequence

import numpy as np

from config import get_settings
from models.document import ChunkRecord
from utils.error_handler import RetrievalError
from utils.logger import get_logger

logger = get_logger("vector_store")

COLLECTION_NAME = "studymate_chunks"


class VectorStore:
    def __init__(self, path=None, collection_name: str = COLLECTION_NAME):
        import chromadb

        self.path = str(path or get_settings().chroma_db_path)
        try:
            self._client = chromadb.PersistentClient(path=self.path)
            self._collection = self._client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as exc:
            logger.error("Cannot open vector store at %s: %s", self.path, exc)
            raise RetrievalError(
                "The vector database could not be opened. Check storage permissions "
                "and try again.",
                cause=exc,
            ) from exc

    @property
    def collection(self):
        return self._collection

    def add_chunks(self, chunks: Sequence[ChunkRecord], embeddings: np.ndarray) -> None:
        """Index chunks with their embeddings and citation metadata."""
        if not chunks:
            return
        if len(chunks) != len(embeddings):
            raise RetrievalError("Chunk/embedding count mismatch while indexing.")
        try:
            self._collection.add(
                ids=[c.chunk_id for c in chunks],
                embeddings=[vector.tolist() for vector in embeddings],
                documents=[c.text for c in chunks],
                metadatas=[
                    {
                        "workspace_id": c.workspace_id,
                        "document_id": c.document_id,
                        "file_name": c.file_name,
                        "page_number": c.page_number,
                        "chunk_index": c.chunk_index,
                    }
                    for c in chunks
                ],
            )
        except Exception as exc:
            logger.error("Indexing failed: %s", exc)
            raise RetrievalError(
                "The document could not be indexed. Please try uploading again.",
                cause=exc,
            ) from exc

    def query(
        self,
        embedding: np.ndarray,
        workspace_id: str,
        document_ids: Iterable[str] | None = None,
        top_k: int = 5,
    ) -> list[dict]:
        """Nearest passages inside one workspace (optionally scoped to documents)."""
        where: dict = {"workspace_id": workspace_id}
        doc_ids = [d for d in (document_ids or []) if d]
        if doc_ids:
            where = {"$and": [where, {"document_id": {"$in": doc_ids}}]}
        try:
            result = self._collection.query(
                query_embeddings=[np.asarray(embedding, dtype=np.float32).tolist()],
                n_results=max(1, int(top_k)),
                where=where,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            logger.error("Vector query failed: %s", exc)
            raise RetrievalError(
                "Search failed while looking up your documents. Please try again.",
                cause=exc,
            ) from exc

        passages: list[dict] = []
        ids = (result.get("ids") or [[]])[0]
        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]
        for chunk_id, text, meta, distance in zip(ids, docs, metas, dists):
            meta = meta or {}
            passages.append(
                {
                    "chunk_id": chunk_id,
                    "text": text or "",
                    "document_id": meta.get("document_id", ""),
                    "workspace_id": meta.get("workspace_id", workspace_id),
                    "file_name": meta.get("file_name", ""),
                    "page_number": int(meta.get("page_number", 0)),
                    "distance": float(distance),
                }
            )
        return passages

    def count_document(self, document_id: str, workspace_id: str | None = None) -> int:
        where: dict = {"document_id": document_id}
        if workspace_id:
            where = {"$and": [where, {"workspace_id": workspace_id}]}
        try:
            result = self._collection.get(where=where, include=[])
            return len(result.get("ids") or [])
        except Exception:  # pragma: no cover
            return 0

    def get_by_ids(self, chunk_ids: Sequence[str], workspace_id: str) -> list[dict]:
        """Fetch stored chunk metadata directly by chunk ID within one workspace."""
        unique_ids = list(dict.fromkeys(cid for cid in chunk_ids if cid))
        if not unique_ids:
            return []
        try:
            result = self._collection.get(
                ids=unique_ids,
                where={"workspace_id": workspace_id},
                include=["metadatas"],
            )
        except Exception as exc:  # pragma: no cover
            logger.warning("Direct chunk lookup failed: %s", exc)
            return []

        rows: list[dict] = []
        ids = result.get("ids") or []
        metas = result.get("metadatas") or []
        for chunk_id, meta in zip(ids, metas):
            meta = meta or {}
            rows.append(
                {
                    "chunk_id": chunk_id,
                    "document_id": meta.get("document_id", ""),
                    "workspace_id": meta.get("workspace_id", workspace_id),
                    "file_name": meta.get("file_name", ""),
                    "page_number": int(meta.get("page_number", 0)),
                }
            )
        return rows

    def delete_document(self, document_id: str, workspace_id: str) -> int:
        """Remove every vector of a document (workspace-scoped, FR/TC-28)."""
        try:
            self._collection.delete(
                where={"$and": [{"document_id": document_id}, {"workspace_id": workspace_id}]}
            )
            return True
        except Exception as exc:
            logger.error("Vector deletion failed for %s: %s", document_id, exc)
            raise RetrievalError(
                "The document's search index could not be removed. Please try again.",
                cause=exc,
            ) from exc

    def delete_workspace(self, workspace_id: str) -> None:
        try:
            self._collection.delete(where={"workspace_id": workspace_id})
        except Exception as exc:  # pragma: no cover
            logger.error("Workspace vector deletion failed: %s", exc)
            raise RetrievalError("Could not clear the workspace index.", cause=exc) from exc


@lru_cache(maxsize=1)
def get_vector_store() -> VectorStore:
    """Process-wide vector store singleton."""
    return VectorStore()
