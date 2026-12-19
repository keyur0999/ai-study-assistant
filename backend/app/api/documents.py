"""Document upload, listing, detail/chunk inspection, and deletion routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_document_service
from app.db.base import get_db
from app.db.models import Document, DocumentChunk, User
from app.schemas.schemas import (
    DocumentChunkResponse,
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentResponse,
)
from app.services.document_service import DocumentService

router = APIRouter(prefix="/api/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
) -> DocumentResponse:
    safe_name, data, file_hash = await doc_service.validate_and_read_pdf(file)
    doc = doc_service.ingest_pdf(
        db,
        user_id=current_user.id,
        filename=safe_name,
        file_bytes=data,
        file_hash=file_hash,
        content_type="application/pdf",
    )
    return DocumentResponse.model_validate(doc)


@router.get("", response_model=DocumentListResponse)
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    docs = (
        db.query(Document)
        .filter(Document.user_id == current_user.id)
        .order_by(Document.created_at.desc())
        .all()
    )
    return DocumentListResponse(
        documents=[DocumentResponse.model_validate(d) for d in docs],
        total=len(docs),
    )


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    preview = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == doc.id, DocumentChunk.user_id == current_user.id)
        .order_by(DocumentChunk.chunk_index)
        .limit(10)
        .all()
    )
    payload = DocumentResponse.model_validate(doc).model_dump()
    payload["chunks_preview"] = [DocumentChunkResponse.model_validate(c) for c in preview]
    return DocumentDetailResponse(**payload)


@router.get("/{document_id}/chunks", response_model=list[DocumentChunkResponse])
def get_document_chunks(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentChunkResponse]:
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == doc.id, DocumentChunk.user_id == current_user.id)
        .order_by(DocumentChunk.chunk_index)
        .all()
    )
    return [DocumentChunkResponse.model_validate(c) for c in chunks]


@router.post("/{document_id}/reprocess", response_model=DocumentResponse)
def reprocess_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
) -> DocumentResponse:
    doc = doc_service.reprocess_document(db, user_id=current_user.id, document_id=document_id)
    return DocumentResponse.model_validate(doc)


@router.delete("/{document_id}")
def delete_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
) -> dict:
    doc = doc_service.delete_document(db, user_id=current_user.id, document_id=document_id)
    return {
        "message": f"Deleted '{doc.filename}' and its indexed vector chunks.",
        "document_id": doc.id,
    }
