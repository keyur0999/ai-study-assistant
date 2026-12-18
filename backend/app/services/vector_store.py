"""Vector store abstraction: ChromaDB when available, persistent local cosine index fallback.

PostgreSQL/SQLite remains the source of truth for ownership and records;
the vector store is strictly a semantic retrieval index filtered by user_id
and optional document_ids.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass
class VectorHit:
    vector_id: str
    text: str
    metadata: dict[str, Any]
    score: float  # Cosine similarity in [-1, 1]


class LocalPersistentVectorStore:
    """Thread-safe JSON + NumPy persistent vector index with metadata filtering.

    Used automatically if ChromaDB isn't installed for the current Python version
    (e.g., fresh Python 3.14 environments) or when VECTOR_STORE_BACKEND=local.
    """

    backend_name = "local-cosine"

    def __init__(self, persist_dir: Path) -> None:
        self.persist_dir = persist_dir
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self._meta_path = self.persist_dir / "metadata.json"
        self._lock = threading.RLock()
        self._records: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self._meta_path.exists():
            self._records = {}
            return
        try:
            with self._meta_path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self._records = data
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not load local vector store (%s); starting fresh.", exc)
            self._records = {}

    def _save(self) -> None:
        tmp = self._meta_path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(self._records, fh)
        tmp.replace(self._meta_path)

    def upsert(
        self,
        ids: Sequence[str],
        embeddings: Sequence[list[float]],
        documents: Sequence[str],
        metadatas: Sequence[dict[str, Any]],
    ) -> None:
        with self._lock:
            for vid, emb, doc, meta in zip(ids, embeddings, documents, metadatas):
                self._records[vid] = {
                    "embedding": emb,
                    "document": doc,
                    "metadata": meta,
                }
            self._save()

    def query(
        self,
        query_embedding: list[float],
        *,
        user_id: str,
        document_ids: Sequence[str] | None = None,
        top_k: int = 5,
    ) -> list[VectorHit]:
        doc_filter = set(document_ids) if document_ids else None
        q = np.asarray(query_embedding, dtype=np.float32)
        q_norm = float(np.linalg.norm(q))
        if q_norm == 0:
            return []
        q = q / q_norm

        hits: list[VectorHit] = []
        with self._lock:
            for vid, entry in self._records.items():
                meta = entry.get("metadata", {})
                # Hard user isolation check
                if meta.get("user_id") != user_id:
                    continue
                if doc_filter is not None and meta.get("document_id") not in doc_filter:
                    continue
                vec = np.asarray(entry.get("embedding", []), dtype=np.float32)
                if vec.shape != q.shape:
                    continue
                v_norm = float(np.linalg.norm(vec))
                if v_norm == 0:
                    continue
                score = float(np.dot(q, vec / v_norm))
                hits.append(
                    VectorHit(
                        vector_id=vid,
                        text=entry.get("document", ""),
                        metadata=dict(meta),
                        score=round(score, 4),
                    )
                )

        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]

    def delete_by_document(self, *, user_id: str, document_id: str) -> int:
        with self._lock:
            to_delete = [
                vid
                for vid, entry in self._records.items()
                if entry.get("metadata", {}).get("user_id") == user_id
                and entry.get("metadata", {}).get("document_id") == document_id
            ]
            for vid in to_delete:
                del self._records[vid]
            if to_delete:
                self._save()
            return len(to_delete)

    def delete_ids(self, ids: Sequence[str]) -> None:
        with self._lock:
            changed = False
            for vid in ids:
                if vid in self._records:
                    del self._records[vid]
                    changed = True
            if changed:
                self._save()


class ChromaVectorStore:
    """ChromaDB persistent vector store with strict metadata filtering."""

    backend_name = "chromadb"

    def __init__(self, persist_dir: Path, collection_name: str = "study_chunks") -> None:
        import chromadb  # Imported lazily so environments without chromadb still boot

        persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(persist_dir))
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert(
        self,
        ids: Sequence[str],
        embeddings: Sequence[list[float]],
        documents: Sequence[str],
        metadatas: Sequence[dict[str, Any]],
    ) -> None:
        if not ids:
            return
        self._collection.upsert(
            ids=list(ids),
            embeddings=list(embeddings),
            documents=list(documents),
            metadatas=list(metadatas),
        )

    def query(
        self,
        query_embedding: list[float],
        *,
        user_id: str,
        document_ids: Sequence[str] | None = None,
        top_k: int = 5,
    ) -> list[VectorHit]:
        where: dict[str, Any]
        if document_ids:
            if len(document_ids) == 1:
                where = {
                    "$and": [
                        {"user_id": user_id},
                        {"document_id": document_ids[0]},
                    ]
                }
            else:
                where = {
                    "$and": [
                        {"user_id": user_id},
                        {"document_id": {"$in": list(document_ids)}},
                    ]
                }
        else:
            where = {"user_id": user_id}

        result = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        ids_list = (result.get("ids") or [[]])[0]
        docs_list = (result.get("documents") or [[]])[0]
        metas_list = (result.get("metadatas") or [[]])[0]
        dists_list = (result.get("distances") or [[]])[0]

        hits: list[VectorHit] = []
        for vid, doc, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
            if meta.get("user_id") != user_id:
                continue
            # Chroma cosine distance = 1 - cosine_similarity
            score = round(max(-1.0, min(1.0, 1.0 - float(dist))), 4)
            hits.append(VectorHit(vector_id=vid, text=doc, metadata=dict(meta), score=score))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]

    def delete_by_document(self, *, user_id: str, document_id: str) -> int:
        existing = self._collection.get(
            where={"$and": [{"user_id": user_id}, {"document_id": document_id}]}
        )
        ids = existing.get("ids") or []
        if ids:
            self._collection.delete(ids=ids)
        return len(ids)

    def delete_ids(self, ids: Sequence[str]) -> None:
        if ids:
            self._collection.delete(ids=list(ids))


VectorStoreType = ChromaVectorStore | LocalPersistentVectorStore

_STORE_CACHE: dict[str, VectorStoreType] = {}


def get_vector_store(settings: Settings | None = None) -> VectorStoreType:
    """Create or retrieve the configured persistent vector store singleton."""
    cfg = settings or get_settings()
    persist_dir = cfg.resolved_chroma_dir()
    cache_key = f"{cfg.vector_store_backend}:{persist_dir}"
    if cache_key in _STORE_CACHE:
        return _STORE_CACHE[cache_key]

    store: VectorStoreType
    if cfg.vector_store_backend in ("auto", "chroma"):
        try:
            store = ChromaVectorStore(persist_dir)
            logger.info("Initialized ChromaDB vector store at %s", persist_dir)
        except Exception as exc:
            if cfg.vector_store_backend == "chroma":
                logger.warning("ChromaDB requested but unavailable (%s); using local fallback.", exc)
            else:
                logger.info("ChromaDB not installed (%s); using persistent local cosine index.", exc)
            store = LocalPersistentVectorStore(persist_dir / "local_index")
    else:
        store = LocalPersistentVectorStore(persist_dir / "local_index")

    _STORE_CACHE[cache_key] = store
    return store


def clear_vector_store_cache() -> None:
    """Helper for test isolation."""
    _STORE_CACHE.clear()
