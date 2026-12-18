"""Semantic retrieval service with user/document scoping and relevance thresholding."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import Document
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorHit, VectorStoreType, get_vector_store


@dataclass
class RetrievedChunk:
    index: int  # 1-indexed citation slot
    vector_id: str
    document_id: str
    document_title: str
    page_number: int
    chunk_index: int
    text: str
    score: float


class RetrievalService:
    """Retrieves relevant chunks belonging strictly to the requesting user."""

    def __init__(
        self,
        settings: Settings | None = None,
        embedding_service: EmbeddingService | None = None,
        vector_store: VectorStoreType | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.embedding_service = embedding_service or EmbeddingService(self.settings)
        self.vector_store = vector_store or get_vector_store(self.settings)

    def retrieve(
        self,
        db: Session,
        *,
        user_id: str,
        query: str,
        document_ids: Sequence[str] | None = None,
        top_k: int | None = None,
        min_score: float | None = None,
    ) -> list[RetrievedChunk]:
        """Verify document ownership in SQL (source of truth), then query vector store."""
        owned_query = db.query(Document).filter(
            Document.user_id == user_id,
            Document.status == "completed",
        )
        if document_ids:
            owned_query = owned_query.filter(Document.id.in_(list(document_ids)))
        owned_docs = owned_query.all()
        if not owned_docs:
            return []

        allowed_doc_ids = [d.id for d in owned_docs]
        doc_titles = {d.id: d.filename for d in owned_docs}

        k = top_k if top_k is not None else self.settings.rag_top_k
        threshold = min_score if min_score is not None else self.settings.min_similarity_score

        query_embedding = self.embedding_service.embed_query(query)
        raw_hits: list[VectorHit] = self.vector_store.query(
            query_embedding,
            user_id=user_id,
            document_ids=allowed_doc_ids,
            top_k=max(k * 2, k),
        )

        # Filter by similarity threshold, double-check ownership, and deduplicate
        results: list[RetrievedChunk] = []
        seen_ids: set[str] = set()
        for hit in raw_hits:
            doc_id = str(hit.metadata.get("document_id", ""))
            if hit.vector_id in seen_ids:
                continue
            if doc_id not in doc_titles:
                continue
            if hit.score < threshold:
                continue
            seen_ids.add(hit.vector_id)
            results.append(
                RetrievedChunk(
                    index=len(results) + 1,
                    vector_id=hit.vector_id,
                    document_id=doc_id,
                    document_title=doc_titles[doc_id],
                    page_number=int(hit.metadata.get("page_number", 1)),
                    chunk_index=int(hit.metadata.get("chunk_index", 0)),
                    text=hit.text,
                    score=hit.score,
                )
            )
            if len(results) >= k:
                break

        return results
