"""Quiz generation (with strict JSON validation & retry) and answer evaluation service."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Sequence

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import AnswerSubmission, Document, DocumentChunk, Question, Quiz, QuizAttempt
from app.schemas.schemas import (
    GeneratedQuizSchema,
    ShortAnswerEvaluationSchema,
)
from app.services.llm_service import LLMService
from app.services.retrieval_service import RetrievalService, RetrievedChunk

logger = logging.getLogger(__name__)


class QuizService:
    """Generates validated quizzes from user documents and evaluates submissions."""

    def __init__(
        self,
        settings: Settings | None = None,
        retrieval_service: RetrievalService | None = None,
        llm_service: LLMService | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.retrieval_service = retrieval_service or RetrievalService(self.settings)
        self.llm_service = llm_service or LLMService(self.settings)

    def generate_quiz(
        self,
        db: Session,
        *,
        user_id: str,
        document_ids: Sequence[str] | None = None,
        topic: str | None = None,
        title: str | None = None,
        question_count: int = 5,
        difficulty: str = "medium",
        include_short_answer: bool = True,
    ) -> Quiz:
        # 1. Verify document ownership & gather context chunks
        doc_query = db.query(Document).filter(
            Document.user_id == user_id, Document.status == "completed"
        )
        if document_ids:
            doc_query = doc_query.filter(Document.id.in_(list(document_ids)))
        docs = doc_query.all()
        if not docs:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Upload and finish processing at least one PDF before generating a quiz.",
            )

        doc_ids = [d.id for d in docs]
        doc_titles = {d.id: d.filename for d in docs}

        if topic and topic.strip():
            chunks = self.retrieval_service.retrieve(
                db,
                user_id=user_id,
                query=topic.strip(),
                document_ids=doc_ids,
                top_k=max(6, question_count),
                min_score=0.05,
            )
        else:
            chunks = []

        # If no topic filter or sparse topic retrieval, pull representative stored chunks
        if not chunks:
            raw_chunks = (
                db.query(DocumentChunk)
                .filter(
                    DocumentChunk.user_id == user_id,
                    DocumentChunk.document_id.in_(doc_ids),
                )
                .order_by(DocumentChunk.chunk_index)
                .limit(max(8, question_count * 2))
                .all()
            )
            chunks = [
                RetrievedChunk(
                    index=i + 1,
                    vector_id=ch.vector_id,
                    document_id=ch.document_id,
                    document_title=doc_titles.get(ch.document_id, "Document"),
                    page_number=ch.page_number,
                    chunk_index=ch.chunk_index,
                    text=ch.text,
                    score=1.0,
                )
                for i, ch in enumerate(raw_chunks)
            ]

        if not chunks:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected document has no extracted chunks available for quiz generation.",
            )

        # 2. Generate + validate with up to 1 retry before local deterministic fallback
        validated: GeneratedQuizSchema | None = None
        provider_used = self.llm_service.provider
        validation_error_text: str | None = None

        for attempt in range(2):
            raw_dict, provider_used = self.llm_service.generate_quiz_raw(
                chunks=chunks,
                question_count=question_count,
                difficulty=difficulty,
                include_short_answer=include_short_answer,
                topic_hint=topic.strip() if topic else None,
                validation_feedback=validation_error_text,
            )
            try:
                validated = GeneratedQuizSchema.model_validate(raw_dict)
                break
            except ValidationError as exc:
                validation_error_text = "; ".join(
                    f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
                    for err in exc.errors()[:5]
                )
                logger.warning(
                    "Generated quiz validation failed (attempt %d): %s",
                    attempt + 1,
                    validation_error_text,
                )

        if validated is None:
            # Never save unvalidated model output; fall back to deterministic grounded generator
            raw_local = self.llm_service._local_generate_quiz(
                chunks=chunks,
                question_count=question_count,
                difficulty=difficulty,
                include_short_answer=include_short_answer,
                topic_hint=topic.strip() if topic else None,
            )
            validated = GeneratedQuizSchema.model_validate(raw_local)
            provider_used = "local-fallback"

        # 3. Persist validated quiz + questions linked to real source documents/pages
        chunk_by_idx = {c.index: c for c in chunks}
        quiz_title = (
            title.strip()
            if title and title.strip()
            else f"{topic.strip()} Quiz" if topic and topic.strip() else f"{docs[0].filename.replace('.pdf', '')} Quiz"
        )[:255]

        quiz = Quiz(
            user_id=user_id,
            document_id=docs[0].id if len(docs) == 1 else None,
            title=quiz_title,
            difficulty=difficulty,
            question_count=len(validated.questions),
            source_doc_ids_json=json.dumps(doc_ids),
            provider_used=provider_used,
        )
        db.add(quiz)
        db.flush()

        for order_idx, q in enumerate(validated.questions):
            src = chunk_by_idx.get(q.citation_index, chunks[order_idx % len(chunks)])
            db.add(
                Question(
                    quiz_id=quiz.id,
                    question_type=q.question_type,
                    topic=q.topic,
                    prompt=q.prompt,
                    options_json=json.dumps(q.options) if q.options is not None else None,
                    answer=q.answer,
                    explanation=q.explanation,
                    difficulty=q.difficulty,
                    source_document_id=src.document_id,
                    source_document_title=src.document_title,
                    source_page=src.page_number,
                    order_index=order_idx,
                )
            )

        db.commit()
        db.refresh(quiz)
        return quiz

    def submit_attempt(
        self,
        db: Session,
        *,
        user_id: str,
        quiz_id: str,
        answers: dict[str, str],
    ) -> QuizAttempt:
        """Score submitted answers, store attempt & per-question feedback."""
        quiz = (
            db.query(Quiz)
            .filter(Quiz.id == quiz_id, Quiz.user_id == user_id)
            .first()
        )
        if quiz is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found.")

        questions = quiz.questions
        if not questions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Quiz has no questions to evaluate.",
            )

        started_at = datetime.now(timezone.utc)
        attempt = QuizAttempt(
            user_id=user_id,
            quiz_id=quiz.id,
            started_at=started_at,
            completed_at=started_at,
            score=0.0,
            correct_count=0,
            total_questions=len(questions),
        )
        db.add(attempt)
        db.flush()

        total_awarded = 0.0
        correct_count = 0

        for q in questions:
            submitted = (answers.get(q.id) or "").strip()

            if q.question_type == "mcq":
                is_correct = submitted.lower() == q.answer.strip().lower()
                awarded = 1.0 if is_correct else 0.0
                if is_correct:
                    correct_count += 1
                feedback = (
                    f"Correct! {q.explanation}"
                    if is_correct
                    else f"Not quite. The correct answer is '{q.answer}'. {q.explanation}"
                )
                submission = AnswerSubmission(
                    attempt_id=attempt.id,
                    question_id=q.id,
                    submitted_answer=submitted,
                    awarded_score=awarded,
                    is_correct=is_correct,
                    feedback=feedback,
                    what_was_correct="Selected the right option." if is_correct else "",
                    what_is_missing="" if is_correct else f"Expected option: {q.answer}.",
                    suggested_correction="" if is_correct else q.answer,
                    is_model_graded=False,
                )
            else:
                eval_dict, is_model_graded = self.llm_service.evaluate_short_answer(
                    prompt=q.prompt,
                    reference_answer=q.answer,
                    submitted_answer=submitted,
                )
                try:
                    ev = ShortAnswerEvaluationSchema.model_validate(eval_dict)
                except ValidationError:
                    ev = ShortAnswerEvaluationSchema(
                        score=0.0,
                        what_was_correct="Could not validate grader output.",
                        what_is_missing="Compare your response manually with the reference answer.",
                        suggested_correction=q.answer,
                        feedback="Please review the reference answer below.",
                    )
                    is_model_graded = False

                awarded = round(ev.score, 2)
                is_correct = awarded >= 0.7
                if is_correct:
                    correct_count += 1
                submission = AnswerSubmission(
                    attempt_id=attempt.id,
                    question_id=q.id,
                    submitted_answer=submitted,
                    awarded_score=awarded,
                    is_correct=is_correct,
                    feedback=ev.feedback,
                    what_was_correct=ev.what_was_correct,
                    what_is_missing=ev.what_is_missing,
                    suggested_correction=ev.suggested_correction,
                    is_model_graded=is_model_graded,
                )

            total_awarded += awarded
            db.add(submission)

        attempt.correct_count = correct_count
        attempt.score = round((total_awarded / len(questions)) * 100.0, 1)
        attempt.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(attempt)
        return attempt
