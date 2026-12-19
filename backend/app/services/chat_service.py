"""RAG study chat service with verified citations and insufficient-context refusal."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Sequence

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import Conversation, Document, Message
from app.schemas.schemas import Citation
from app.services.llm_service import LLMService
from app.services.retrieval_service import RetrievalService, RetrievedChunk

_CITATION_REF_RE = re.compile(r"\[(\d+)\]")


def _build_excerpt(text: str, max_len: int = 220) -> str:
    compact = " ".join(text.split())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 1].rsplit(" ", 1)[0] + "…"


class ChatService:
    """Orchestrates retrieval, grounded generation, citation verification, and persistence."""

    def __init__(
        self,
        settings: Settings | None = None,
        retrieval_service: RetrievalService | None = None,
        llm_service: LLMService | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.retrieval_service = retrieval_service or RetrievalService(self.settings)
        self.llm_service = llm_service or LLMService(self.settings)

    def ask(
        self,
        db: Session,
        *,
        user_id: str,
        question: str,
        document_ids: Sequence[str] | None = None,
        conversation_id: str | None = None,
        difficulty_level: str = "intermediate",
    ) -> dict:
        # 1. Load or create conversation (enforcing ownership)
        conv: Conversation | None = None
        if conversation_id:
            conv = (
                db.query(Conversation)
                .filter(Conversation.id == conversation_id, Conversation.user_id == user_id)
                .first()
            )
            if conv is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Conversation not found.",
                )
            scoped_doc_ids = list(document_ids) if document_ids else json.loads(conv.document_ids_json or "[]")
        else:
            scoped_doc_ids = list(document_ids or [])
            title = question.strip()[:72] + ("…" if len(question.strip()) > 72 else "")
            conv = Conversation(
                user_id=user_id,
                title=title or "New Study Chat",
                document_ids_json=json.dumps(scoped_doc_ids),
            )
            db.add(conv)
            db.commit()
            db.refresh(conv)

        # Verify explicitly selected docs belong to this user
        if scoped_doc_ids:
            owned_count = (
                db.query(Document)
                .filter(Document.user_id == user_id, Document.id.in_(scoped_doc_ids))
                .count()
            )
            if owned_count != len(set(scoped_doc_ids)):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="One or more selected documents were not found.",
                )

        # Update stored scope if changed
        conv.document_ids_json = json.dumps(scoped_doc_ids)
        conv.updated_at = datetime.now(timezone.utc)

        # 2. Save user message
        user_msg = Message(
            conversation_id=conv.id,
            role="user",
            content=question,
            citations_json="[]",
        )
        db.add(user_msg)
        db.commit()
        db.refresh(user_msg)

        # 3. Check if user has any completed documents in scope
        doc_check = db.query(Document).filter(
            Document.user_id == user_id, Document.status == "completed"
        )
        if scoped_doc_ids:
            doc_check = doc_check.filter(Document.id.in_(scoped_doc_ids))
        has_docs = doc_check.count() > 0

        if not has_docs:
            answer = (
                "No processed study documents are available in the current selection. "
                "Please upload and finish processing a PDF first so I can ground my answer in your material."
            )
            insufficient = True
            citations: list[Citation] = []
            provider_used = "system"
            retrieved: list[RetrievedChunk] = []
        else:
            # 4. Intent-aware retrieval strictly scoped to user_id and selected documents
            retrieved, intent = self.retrieval_service.retrieve_with_intent(
                db,
                user_id=user_id,
                query=question,
                document_ids=scoped_doc_ids or None,
            )

            # 5. Honest refusal when retrieval finds no sufficiently relevant passage
            if not retrieved:
                if intent.mode == "page" and intent.target_pages:
                    wanted = ", ".join(str(p) for p in intent.target_pages)
                    answer = (
                        f"Page {wanted} was not found in the selected document(s). "
                        "Check the document's page count in the Documents tab and try another page number."
                    )
                else:
                    answer = (
                        "The uploaded study material does not contain enough relevant information "
                        "to answer this question reliably. Try rephrasing with terms from your PDF, "
                        "asking to 'summarize this PDF', or asking for a specific page (e.g., 'explain page 1')."
                    )
                insufficient = True
                citations = []
                provider_used = self.llm_service.provider
            else:
                answer, provider_used = self.llm_service.answer_grounded(
                    question=question,
                    chunks=retrieved,
                    difficulty_level=difficulty_level,
                    query_mode=intent.mode,
                    target_pages=intent.target_pages,
                )
                insufficient = False
                citations = self._verify_citations(answer, retrieved)

        # 6. Persist assistant message with verified citations
        assistant_msg = Message(
            conversation_id=conv.id,
            role="assistant",
            content=answer,
            citations_json=json.dumps([c.model_dump() for c in citations]),
            insufficient_context=insufficient,
            provider_used=provider_used,
        )
        db.add(assistant_msg)
        db.commit()
        db.refresh(assistant_msg)

        return {
            "conversation_id": conv.id,
            "conversation_title": conv.title,
            "user_message_id": user_msg.id,
            "assistant_message_id": assistant_msg.id,
            "answer": answer,
            "citations": citations,
            "insufficient_context": insufficient,
            "provider_used": provider_used,
            "retrieved_chunks": len(retrieved),
        }

    @staticmethod
    def _verify_citations(answer: str, retrieved: list[RetrievedChunk]) -> list[Citation]:
        """Never fabricate references: only emit citations matching actually retrieved chunks."""
        chunk_by_idx = {c.index: c for c in retrieved}
        cited_indices = [int(m) for m in _CITATION_REF_RE.findall(answer)]
        unique_valid = []
        for idx in cited_indices:
            if idx in chunk_by_idx and idx not in unique_valid:
                unique_valid.append(idx)

        # If model answered without explicit [n], attach top retrieved sources for traceability
        if not unique_valid:
            unique_valid = [c.index for c in retrieved[:3]]

        return [
            Citation(
                index=chunk_by_idx[idx].index,
                document_id=chunk_by_idx[idx].document_id,
                document_title=chunk_by_idx[idx].document_title,
                page_number=chunk_by_idx[idx].page_number,
                chunk_index=chunk_by_idx[idx].chunk_index,
                excerpt=_build_excerpt(chunk_by_idx[idx].text),
                score=chunk_by_idx[idx].score,
            )
            for idx in unique_valid
        ]
