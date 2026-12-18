"""RAG chat and conversation history routes."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_chat_service, get_current_user
from app.db.base import get_db
from app.db.models import Conversation, User
from app.schemas.schemas import (
    ChatRequest,
    ChatResponse,
    Citation,
    ConversationDetailResponse,
    ConversationSummaryResponse,
    MessageResponse,
)
from app.services.chat_service import ChatService

router = APIRouter(prefix="/api", tags=["RAG Chat & Conversations"])


@router.post("/chat", response_model=ChatResponse)
def send_chat_message(
    req: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    chat_service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    result = chat_service.ask(
        db,
        user_id=current_user.id,
        question=req.message,
        document_ids=req.document_ids,
        conversation_id=req.conversation_id,
        difficulty_level=req.difficulty_level,
    )
    return ChatResponse(**result)


@router.get("/conversations", response_model=list[ConversationSummaryResponse])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationSummaryResponse]:
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return [
        ConversationSummaryResponse(
            id=c.id,
            title=c.title,
            document_ids=json.loads(c.document_ids_json or "[]"),
            message_count=len(c.messages),
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in convs
    ]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    messages = [
        MessageResponse(
            id=m.id,
            role=m.role,
            content=m.content,
            citations=[Citation(**item) for item in json.loads(m.citations_json or "[]")],
            insufficient_context=m.insufficient_context,
            provider_used=m.provider_used,
            created_at=m.created_at,
        )
        for m in conv.messages
    ]
    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        document_ids=json.loads(conv.document_ids_json or "[]"),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=messages,
    )


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"message": "Conversation deleted.", "conversation_id": conversation_id}
