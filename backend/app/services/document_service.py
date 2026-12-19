"""Document upload validation, PyMuPDF text extraction, cleaning, and chunking."""

from __future__ import annotations

import hashlib
import logging
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import pymupdf
from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import Document, DocumentChunk
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStoreType, get_vector_store

logger = logging.getLogger(__name__)

_PDF_MAGIC = b"%PDF-"
_ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",  # Some browsers/curl send octet-stream; we verify magic bytes too
}
_WHITESPACE_RE = re.compile(r"[ \t]{2,}")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_PAGE_NUMBER_LINE_RE = re.compile(r"^\s*(?:page\s+)?\d+(?:\s*(?:of|/)\s*\d+)?\s*$", re.IGNORECASE)
_ORPHAN_BULLET_RE = re.compile(r"^[\u2022\u00b7\u25aa\u25e6\-\*]+$")


@dataclass
class ExtractedPage:
    page_number: int  # 1-indexed
    text: str


@dataclass
class ChunkPayload:
    chunk_index: int
    page_number: int
    text: str
    token_count: int


def sanitize_display_filename(filename: str) -> str:
    """Keep a clean, safe display filename with no directory traversal components."""
    base = Path(filename.replace("\\", "/")).name.strip()
    cleaned = re.sub(r"[^\w.\- ()]+", "_", base)
    return (cleaned or "document.pdf")[:255]


def _estimate_tokens(text: str) -> int:
    return max(1, len(text.split()))


def clean_pages(raw_pages: list[ExtractedPage]) -> list[ExtractedPage]:
    """Remove repeated headers/footers, bare page numbers, and excessive whitespace."""
    if not raw_pages:
        return []

    # Detect lines that repeat on the first/last line across >= 3 pages (headers/footers)
    first_lines: Counter[str] = Counter()
    last_lines: Counter[str] = Counter()
    split_pages: list[tuple[int, list[str]]] = []

    for page in raw_pages:
        lines: list[str] = []
        for raw_ln in page.text.splitlines():
            # Preserve light code indentation (<=4 spaces) while collapsing wide sort=True gaps
            leading = len(raw_ln) - len(raw_ln.lstrip(" "))
            collapsed = _WHITESPACE_RE.sub(" ", raw_ln.strip())
            if not collapsed or _ORPHAN_BULLET_RE.match(collapsed):
                continue
            prefix = "    " if leading >= 4 and len(collapsed) < 100 else ""
            lines.append(f"{prefix}{collapsed}")
        split_pages.append((page.page_number, lines))
        if lines:
            first_lines[lines[0].strip()] += 1
            last_lines[lines[-1].strip()] += 1

    min_repeat = max(3, int(len(raw_pages) * 0.6))
    repeated_headers = {line for line, cnt in first_lines.items() if cnt >= min_repeat and len(line) <= 120}
    repeated_footers = {line for line, cnt in last_lines.items() if cnt >= min_repeat and len(line) <= 120}

    cleaned_pages: list[ExtractedPage] = []
    for page_num, lines in split_pages:
        kept: list[str] = []
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if idx == 0 and stripped in repeated_headers:
                continue
            if idx == len(lines) - 1 and stripped in repeated_footers:
                continue
            if _PAGE_NUMBER_LINE_RE.match(stripped):
                continue
            kept.append(line)
        merged = "\n".join(kept)
        merged = _MULTI_NEWLINE_RE.sub("\n\n", merged).strip()
        if merged:
            cleaned_pages.append(ExtractedPage(page_number=page_num, text=merged))
    return cleaned_pages


def extract_pdf_pages(file_path: Path) -> tuple[int, list[ExtractedPage]]:
    """Extract text page-by-page using PyMuPDF.

    Returns (total_page_count, non_empty_cleaned_pages).
    Raises ValueError with an actionable message for corrupt, encrypted, or empty/scanned PDFs.
    """
    try:
        pdf = pymupdf.open(file_path)
    except Exception as exc:
        raise ValueError(f"Could not read PDF file (corrupted or invalid format): {exc}") from exc

    try:
        if pdf.needs_pass:
            raise ValueError("Password-protected PDFs are not supported. Upload an unlocked PDF.")
        total_pages = pdf.page_count
        if total_pages == 0:
            raise ValueError("The uploaded PDF contains zero pages.")

        raw_pages: list[ExtractedPage] = []
        for idx in range(total_pages):
            page = pdf.load_page(idx)
            # sort=True preserves visual top-to-bottom reading order so explanations stay beside code/examples
            text = page.get_text("text", sort=True) or ""
            if text.strip():
                raw_pages.append(ExtractedPage(page_number=idx + 1, text=text))

        if not raw_pages:
            raise ValueError(
                "No selectable text was found in this PDF. It appears to be empty or scanned "
                "(OCR is not enabled in this version)."
            )
        cleaned = clean_pages(raw_pages)
        if not cleaned:
            raise ValueError("PDF text became empty after cleaning headers/footers.")
        return total_pages, cleaned
    finally:
        pdf.close()


def chunk_pages(
    pages: list[ExtractedPage],
    *,
    chunk_size: int = 900,
    chunk_overlap: int = 150,
    max_chunks: int = 400,
) -> list[ChunkPayload]:
    """Split cleaned page text into overlapping chunks while preserving page attribution."""
    if chunk_overlap >= chunk_size:
        chunk_overlap = max(0, chunk_size // 4)

    chunks: list[ChunkPayload] = []
    chunk_index = 0

    for page in pages:
        text = page.text.strip()
        if not text:
            continue
        start = 0
        length = len(text)
        while start < length:
            if chunk_index >= max_chunks:
                logger.warning("Reached max_chunks=%d; truncating remaining text.", max_chunks)
                return chunks

            end = min(length, start + chunk_size)
            # Prefer snapping to a sentence or word boundary for cleaner chunks
            if end < length:
                search_start = max(start + int(chunk_size * 0.6), start + 1)
                boundary = max(
                    text.rfind("\n\n", search_start, end),
                    text.rfind(". ", search_start, end),
                    text.rfind("? ", search_start, end),
                    text.rfind("! ", search_start, end),
                )
                if boundary != -1:
                    end = boundary + 1
                else:
                    space = text.rfind(" ", search_start, end)
                    if space != -1:
                        end = space

            snippet = text[start:end].strip()
            if len(snippet) >= 20 or (len(snippet) > 0 and length <= 40):
                chunks.append(
                    ChunkPayload(
                        chunk_index=chunk_index,
                        page_number=page.page_number,
                        text=snippet,
                        token_count=_estimate_tokens(snippet),
                    )
                )
                chunk_index += 1

            if end >= length:
                break
            next_start = max(start + 1, end - chunk_overlap)
            start = next_start

    return chunks


class DocumentService:
    """Handles full PDF lifecycle: validate → store → extract → chunk → embed → index → delete."""

    def __init__(
        self,
        settings: Settings | None = None,
        embedding_service: EmbeddingService | None = None,
        vector_store: VectorStoreType | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.embedding_service = embedding_service or EmbeddingService(self.settings)
        self.vector_store = vector_store or get_vector_store(self.settings)

    async def validate_and_read_pdf(self, file: UploadFile) -> tuple[str, bytes, str]:
        """Validate filename, extension, MIME type, size limit, and PDF magic bytes."""
        if not file.filename:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No file selected.")

        safe_name = sanitize_display_filename(file.filename)
        if not safe_name.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only PDF files (.pdf) are supported.",
            )

        content_type = (file.content_type or "application/pdf").split(";")[0].strip().lower()
        if content_type not in _ALLOWED_MIME_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file type '{content_type}'. Only PDF files are allowed.",
            )

        # Read up to max_size + 1 to enforce limit without unbounded memory usage
        limit = self.settings.max_upload_size_bytes
        data = await file.read(limit + 1)
        if len(data) == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
        if len(data) > limit:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {self.settings.max_upload_size_mb} MB.",
            )
        if not data.startswith(_PDF_MAGIC):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PDF header. File content does not appear to be a valid PDF.",
            )

        file_hash = hashlib.sha256(data).hexdigest()
        return safe_name, data, file_hash

    def ingest_pdf(
        self,
        db: Session,
        *,
        user_id: str,
        filename: str,
        file_bytes: bytes,
        file_hash: str,
        content_type: str = "application/pdf",
    ) -> Document:
        """Persist document record, extract & chunk text, embed, and index vectors."""
        # Check for duplicate active upload by same user
        duplicate = (
            db.query(Document)
            .filter(
                Document.user_id == user_id,
                Document.file_hash == file_hash,
                Document.status == "completed",
            )
            .first()
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"This PDF was already uploaded as '{duplicate.filename}'.",
            )

        # Save using a UUID filename inside the user's isolated folder (no path traversal)
        user_dir = self.settings.resolved_storage_dir() / user_id
        user_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid4().hex}.pdf"
        storage_path = (user_dir / stored_name).resolve()

        try:
            storage_path.write_bytes(file_bytes)
        except OSError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to store uploaded file: {exc}",
            ) from exc

        doc = Document(
            user_id=user_id,
            filename=filename,
            storage_path=str(storage_path),
            file_hash=file_hash,
            file_size_bytes=len(file_bytes),
            content_type=content_type,
            status="queued",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        # Transition to processing -> completed / failed
        doc.status = "processing"
        db.commit()

        try:
            total_pages, cleaned_pages = extract_pdf_pages(storage_path)
            chunk_payloads = chunk_pages(
                cleaned_pages,
                chunk_size=self.settings.chunk_size,
                chunk_overlap=self.settings.chunk_overlap,
                max_chunks=self.settings.max_chunks_per_doc,
            )
            if not chunk_payloads:
                raise ValueError("No usable text chunks could be created from this PDF.")

            embeddings = self.embedding_service.embed_texts(
                [c.text for c in chunk_payloads], is_query=False
            )

            vector_ids: list[str] = []
            metadatas: list[dict[str, object]] = []
            db_chunks: list[DocumentChunk] = []

            for payload in chunk_payloads:
                vector_id = f"{doc.id}:{payload.chunk_index}"
                vector_ids.append(vector_id)
                metadatas.append(
                    {
                        "user_id": user_id,
                        "document_id": doc.id,
                        "document_title": doc.filename,
                        "page_number": payload.page_number,
                        "chunk_index": payload.chunk_index,
                    }
                )
                db_chunks.append(
                    DocumentChunk(
                        document_id=doc.id,
                        user_id=user_id,
                        chunk_index=payload.chunk_index,
                        page_number=payload.page_number,
                        text=payload.text,
                        vector_id=vector_id,
                        token_count=payload.token_count,
                    )
                )

            self.vector_store.upsert(
                ids=vector_ids,
                embeddings=embeddings,
                documents=[c.text for c in chunk_payloads],
                metadatas=metadatas,
            )

            db.add_all(db_chunks)
            doc.page_count = total_pages
            doc.chunk_count = len(db_chunks)
            doc.status = "completed"
            doc.error_message = None
            db.commit()
            db.refresh(doc)
            return doc

        except Exception as exc:
            db.rollback()
            # Clean up any partial vector writes
            try:
                self.vector_store.delete_by_document(user_id=user_id, document_id=doc.id)
            except Exception:
                pass
            doc = db.query(Document).filter(Document.id == doc.id).first()
            if doc:
                doc.status = "failed"
                doc.error_message = str(exc)[:500]
                db.commit()
                db.refresh(doc)
            logger.warning("Document processing failed for '%s': %s", filename, exc)
            return doc

    def delete_document(self, db: Session, *, user_id: str, document_id: str) -> Document:
        """Delete a user's document, its vector index entries, DB chunks, and stored file."""
        doc = (
            db.query(Document)
            .filter(Document.id == document_id, Document.user_id == user_id)
            .first()
        )
        if doc is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

        # 1. Remove vectors first
        try:
            self.vector_store.delete_by_document(user_id=user_id, document_id=doc.id)
        except Exception as exc:
            logger.warning("Vector cleanup warning for %s: %s", doc.id, exc)

        # 2. Remove file from disk (guarded inside configured storage directory)
        try:
            storage_root = self.settings.resolved_storage_dir().resolve()
            file_path = Path(doc.storage_path).resolve()
            if file_path.exists() and storage_root in file_path.parents:
                file_path.unlink()
        except OSError as exc:
            logger.warning("Could not delete file '%s': %s", doc.storage_path, exc)

        # 3. Delete DB record (cascades document_chunks)
        db.delete(doc)
        db.commit()
        return doc

    def reprocess_document(self, db: Session, *, user_id: str, document_id: str) -> Document:
        """Re-extract, re-chunk, re-embed, and re-index an existing uploaded PDF."""
        doc = (
            db.query(Document)
            .filter(Document.id == document_id, Document.user_id == user_id)
            .first()
        )
        if doc is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

        storage_path = Path(doc.storage_path).resolve()
        if not storage_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Original PDF file is missing from storage.",
            )

        # Clear old vectors and DB chunks first
        try:
            self.vector_store.delete_by_document(user_id=user_id, document_id=doc.id)
        except Exception as exc:
            logger.warning("Vector cleanup warning during reprocess for %s: %s", doc.id, exc)

        db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
        doc.status = "processing"
        doc.error_message = None
        db.commit()

        try:
            total_pages, cleaned_pages = extract_pdf_pages(storage_path)
            chunk_payloads = chunk_pages(
                cleaned_pages,
                chunk_size=self.settings.chunk_size,
                chunk_overlap=self.settings.chunk_overlap,
                max_chunks=self.settings.max_chunks_per_doc,
            )
            if not chunk_payloads:
                raise ValueError("No usable text chunks could be created from this PDF.")

            embeddings = self.embedding_service.embed_texts(
                [c.text for c in chunk_payloads], is_query=False
            )

            vector_ids: list[str] = []
            metadatas: list[dict[str, object]] = []
            db_chunks: list[DocumentChunk] = []

            for payload in chunk_payloads:
                vector_id = f"{doc.id}:{payload.chunk_index}"
                vector_ids.append(vector_id)
                metadatas.append(
                    {
                        "user_id": user_id,
                        "document_id": doc.id,
                        "document_title": doc.filename,
                        "page_number": payload.page_number,
                        "chunk_index": payload.chunk_index,
                    }
                )
                db_chunks.append(
                    DocumentChunk(
                        document_id=doc.id,
                        user_id=user_id,
                        chunk_index=payload.chunk_index,
                        page_number=payload.page_number,
                        text=payload.text,
                        vector_id=vector_id,
                        token_count=payload.token_count,
                    )
                )

            self.vector_store.upsert(
                ids=vector_ids,
                embeddings=embeddings,
                documents=[c.text for c in chunk_payloads],
                metadatas=metadatas,
            )

            db.add_all(db_chunks)
            doc.page_count = total_pages
            doc.chunk_count = len(db_chunks)
            doc.status = "completed"
            doc.error_message = None
            db.commit()
            db.refresh(doc)
            return doc
        except Exception as exc:
            db.rollback()
            doc = db.query(Document).filter(Document.id == doc.id).first()
            if doc:
                doc.status = "failed"
                doc.error_message = str(exc)[:500]
                db.commit()
                db.refresh(doc)
            logger.warning("Reprocess failed for '%s': %s", doc.filename if doc else document_id, exc)
            return doc
