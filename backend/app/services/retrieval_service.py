"""Semantic + hybrid retrieval service with intent routing, user/doc scoping, and thresholding."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal, Sequence

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import Document, DocumentChunk
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorHit, VectorStoreType, get_vector_store

QueryMode = Literal["qa", "overview", "page"]

_WORD_NUMBERS = {
    "one": 1, "first": 1,
    "two": 2, "second": 2,
    "three": 3, "third": 3,
    "four": 4, "fourth": 4,
    "five": 5, "fifth": 5,
    "six": 6, "sixth": 6,
    "seven": 7, "seventh": 7,
    "eight": 8, "eighth": 8,
    "nine": 9, "ninth": 9,
    "ten": 10, "tenth": 10,
    "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20,
}

_PAGE_RANGE_RE = re.compile(
    r"\b(?:pages?|pgs?\.?|p\.?)\s*(\d{1,3})\s*(?:-|to|through)\s*(\d{1,3})\b",
    re.IGNORECASE,
)
_PAGE_NUM_RE = re.compile(
    r"\b(?:pages?|pgs?\.?|p\.?)\s*(\d{1,3})\b",
    re.IGNORECASE,
)
_WORD_NUM_GROUP = "|".join(_WORD_NUMBERS.keys())
_PAGE_WORD_RE = re.compile(
    rf"\b(?:pages?\s+({_WORD_NUM_GROUP})|({_WORD_NUM_GROUP})\s+page)\b",
    re.IGNORECASE,
)
_LAST_PAGE_RE = re.compile(r"\b(?:last|final)\s+page\b", re.IGNORECASE)

# Broad summary / overview / topic-listing queries (including common typos like "sumriz")
_OVERVIEW_RE = re.compile(
    r"(?:"
    r"\b(?:sum+ar[iy]z\w*|sum+ar+y|sumr[iy]z\w*|sumery|overv[ie]+w|tl;?\s*dr|outline|table of contents|syllabus)\b"
    r"|\b(?:all|main|key|major|every)\s+(?:the\s+)?(?:topics?|concepts?|points?|sections?|chapters?|headings?|ideas?)\b"
    r"|\b(?:list|show|give|tell|extract|what\s+are|what(?:'s|\s+is))\b.{0,28}\b(?:topics?|concepts?|covered|in\s+(?:this|the|my)\s+(?:pdf|doc\w*|notes?|file|material|cheatsheet))\b"
    r"|\b(?:explain|expain|explian|explin|read|describe|teach|walk\s+me\s+through|break\s*down|go\s+through)\b.{0,28}\b(?:(?:this|the|my|whole|entire|full|all)\s+)?(?:pdf|doc(?:ument)?|notes?|file|material|cheatsheet|topics?\s+from\s+(?:the\s+|this\s+|my\s+)?(?:pdf|doc\w*|notes?))\b"
    r"|\b(?:whole|entire|full)\s+(?:pdf|document|notes?|file)\b"
    r")",
    re.IGNORECASE,
)

_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")
_LEXICAL_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "have", "has", "had", "not", "but", "can", "will", "into", "about", "what",
        "when", "where", "which", "who", "why", "how", "does", "did", "your", "their",
        "there", "these", "those", "been", "being", "than", "then", "also", "more",
        "most", "some", "such", "only", "very", "just", "over", "under", "between",
        "explain", "expain", "explian", "tell", "give", "show", "define", "describe",
        "please", "help", "understand", "mean", "meaning", "pdf", "doc", "document",
        "notes", "file", "page", "pages", "topic", "topics", "example", "examples",
    }
)


@dataclass
class QueryIntent:
    mode: QueryMode = "qa"
    target_pages: list[int] = field(default_factory=list)
    use_last_page: bool = False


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


def analyze_query_intent(query: str) -> QueryIntent:
    """Detect whether the user wants specific page(s), a whole-PDF overview, or targeted QA."""
    text = query.strip()

    # 1. Explicit page reference(s)
    pages: list[int] = []
    use_last = bool(_LAST_PAGE_RE.search(text))

    for m in _PAGE_RANGE_RE.finditer(text):
        start, end = int(m.group(1)), int(m.group(2))
        if 1 <= start <= end <= 500:
            pages.extend(range(start, min(end, start + 10) + 1))

    for m in _PAGE_NUM_RE.finditer(text):
        num = int(m.group(1))
        if 1 <= num <= 500 and num not in pages:
            pages.append(num)

    for m in _PAGE_WORD_RE.finditer(text):
        word = (m.group(1) or m.group(2) or "").lower()
        if word in _WORD_NUMBERS:
            num = _WORD_NUMBERS[word]
            if num not in pages:
                pages.append(num)

    if pages or use_last:
        pages.sort()
        return QueryIntent(mode="page", target_pages=pages[:10], use_last_page=use_last)

    # 2. Broad summary / overview / topic-listing requests
    if _OVERVIEW_RE.search(text):
        return QueryIntent(mode="overview")

    # 3. Default targeted semantic + lexical Q&A
    return QueryIntent(mode="qa")


def _query_content_terms(query: str) -> list[str]:
    terms = []
    for raw in _TOKEN_RE.findall(query.lower()):
        if raw in _LEXICAL_STOPWORDS:
            continue
        # Allow short technical tokens (e.g., "if", "os", "ai", "io") as well as normal words
        if len(raw) >= 2:
            terms.append(raw)
    return list(dict.fromkeys(terms))


def _lexical_overlap_score(terms: list[str], text: str) -> float:
    """Compute a normalized lexical overlap score (0..1) for hybrid ranking."""
    if not terms or not text:
        return 0.0
    lower_text = text.lower()
    chunk_tokens = set(_TOKEN_RE.findall(lower_text))
    hits = 0.0
    for term in terms:
        if term in chunk_tokens:
            hits += 1.0
        elif len(term) >= 4 and term in lower_text:
            hits += 0.75
    return round(min(1.0, hits / len(terms)), 4)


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

    def retrieve_with_intent(
        self,
        db: Session,
        *,
        user_id: str,
        query: str,
        document_ids: Sequence[str] | None = None,
        top_k: int | None = None,
        min_score: float | None = None,
    ) -> tuple[list[RetrievedChunk], QueryIntent]:
        """Verify ownership in SQL (source of truth), then retrieve according to intent."""
        intent = analyze_query_intent(query)

        owned_query = db.query(Document).filter(
            Document.user_id == user_id,
            Document.status == "completed",
        )
        if document_ids:
            owned_query = owned_query.filter(Document.id.in_(list(document_ids)))
        owned_docs = owned_query.all()
        if not owned_docs:
            return [], intent

        allowed_doc_ids = [d.id for d in owned_docs]
        doc_titles = {d.id: d.filename for d in owned_docs}

        # Mode A: Explicit page lookup ("explain page one", "page 2-3", "last page")
        if intent.mode == "page":
            target_pages = list(intent.target_pages)
            if intent.use_last_page:
                max_page = max((d.page_count or 1 for d in owned_docs), default=1)
                if max_page not in target_pages:
                    target_pages.append(max_page)
                intent.target_pages = sorted(target_pages)

            page_chunks = (
                db.query(DocumentChunk)
                .filter(
                    DocumentChunk.user_id == user_id,
                    DocumentChunk.document_id.in_(allowed_doc_ids),
                    DocumentChunk.page_number.in_(target_pages),
                )
                .order_by(DocumentChunk.document_id, DocumentChunk.page_number, DocumentChunk.chunk_index)
                .limit(12)
                .all()
            )
            return [self._to_retrieved(i + 1, ch, doc_titles, 1.0) for i, ch in enumerate(page_chunks)], intent

        # Mode B: Overview / summary / list topics ("explain pdf", "sumriz pdf", "topics")
        if intent.mode == "overview":
            all_chunks = (
                db.query(DocumentChunk)
                .filter(
                    DocumentChunk.user_id == user_id,
                    DocumentChunk.document_id.in_(allowed_doc_ids),
                )
                .order_by(DocumentChunk.document_id, DocumentChunk.page_number, DocumentChunk.chunk_index)
                .all()
            )
            if not all_chunks:
                return [], intent
            # Keep up to 12 chunks evenly spread across the document so every page/topic is represented
            max_overview = 12
            if len(all_chunks) <= max_overview:
                selected = all_chunks
            else:
                step = (len(all_chunks) - 1) / (max_overview - 1)
                indices = sorted({round(i * step) for i in range(max_overview)})
                selected = [all_chunks[i] for i in indices]
            return [self._to_retrieved(i + 1, ch, doc_titles, 1.0) for i, ch in enumerate(selected)], intent

        # Mode C: Targeted hybrid Q&A (vector cosine + lexical match boost)
        k = top_k if top_k is not None else self.settings.rag_top_k
        threshold = min_score if min_score is not None else self.settings.min_similarity_score
        terms = _query_content_terms(query)

        query_embedding = self.embedding_service.embed_query(query)
        raw_hits: list[VectorHit] = self.vector_store.query(
            query_embedding,
            user_id=user_id,
            document_ids=allowed_doc_ids,
            top_k=max(k * 3, 12),
        )

        # Merge vector hits with SQL lexical candidates so short terms (e.g., "OOP", "if", "def") always match
        scored_map: dict[str, tuple[float, DocumentChunk | None, VectorHit | None]] = {}
        for hit in raw_hits:
            doc_id = str(hit.metadata.get("document_id", ""))
            if doc_id not in doc_titles:
                continue
            lex = _lexical_overlap_score(terms, hit.text)
            combined = max(hit.score, round(hit.score * 0.55 + lex * 0.45, 4), round(lex * 0.72, 4))
            # Gate weak hits cleanly: require semantic similarity >= threshold OR solid lexical match
            if hit.score >= threshold or (lex >= 0.45 and len(terms) > 0):
                scored_map[hit.vector_id] = (combined, None, hit)

        if terms:
            sql_chunks = (
                db.query(DocumentChunk)
                .filter(
                    DocumentChunk.user_id == user_id,
                    DocumentChunk.document_id.in_(allowed_doc_ids),
                )
                .limit(200)
                .all()
            )
            for ch in sql_chunks:
                if ch.vector_id in scored_map:
                    continue
                lex = _lexical_overlap_score(terms, ch.text)
                if lex >= 0.5:
                    scored_map[ch.vector_id] = (round(lex * 0.72, 4), ch, None)

        ranked = sorted(scored_map.values(), key=lambda item: item[0], reverse=True)
        results: list[RetrievedChunk] = []
        for score, sql_ch, hit in ranked[:k]:
            if hit is not None:
                doc_id = str(hit.metadata.get("document_id", ""))
                results.append(
                    RetrievedChunk(
                        index=len(results) + 1,
                        vector_id=hit.vector_id,
                        document_id=doc_id,
                        document_title=doc_titles[doc_id],
                        page_number=int(hit.metadata.get("page_number", 1)),
                        chunk_index=int(hit.metadata.get("chunk_index", 0)),
                        text=hit.text,
                        score=round(min(1.0, score), 4),
                    )
                )
            elif sql_ch is not None:
                results.append(self._to_retrieved(len(results) + 1, sql_ch, doc_titles, min(1.0, score)))

        return results, intent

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
        chunks, _ = self.retrieve_with_intent(
            db,
            user_id=user_id,
            query=query,
            document_ids=document_ids,
            top_k=top_k,
            min_score=min_score,
        )
        return chunks

    @staticmethod
    def _to_retrieved(
        index: int,
        ch: DocumentChunk,
        doc_titles: dict[str, str],
        score: float,
    ) -> RetrievedChunk:
        return RetrievedChunk(
            index=index,
            vector_id=ch.vector_id,
            document_id=ch.document_id,
            document_title=doc_titles.get(ch.document_id, "Document"),
            page_number=ch.page_number,
            chunk_index=ch.chunk_index,
            text=ch.text,
            score=score,
        )
