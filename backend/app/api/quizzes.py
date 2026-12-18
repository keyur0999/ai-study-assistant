"""Quiz generation, listing, retrieval, submission, and attempt history routes."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_quiz_service
from app.db.base import get_db
from app.db.models import Quiz, QuizAttempt, User
from app.schemas.schemas import (
    EvaluatedAnswerResponse,
    QuestionPublicResponse,
    QuizAttemptResponse,
    QuizAttemptSummaryResponse,
    QuizGenerateRequest,
    QuizResponse,
    QuizSubmitRequest,
    QuizSummaryResponse,
)
from app.services.quiz_service import QuizService

router = APIRouter(prefix="/api/quizzes", tags=["Quizzes"])


def _serialize_quiz(quiz: Quiz) -> QuizResponse:
    return QuizResponse(
        id=quiz.id,
        title=quiz.title,
        difficulty=quiz.difficulty,
        question_count=quiz.question_count,
        document_id=quiz.document_id,
        source_doc_ids=json.loads(quiz.source_doc_ids_json or "[]"),
        provider_used=quiz.provider_used,
        created_at=quiz.created_at,
        questions=[
            QuestionPublicResponse(
                id=q.id,
                question_type=q.question_type,
                topic=q.topic,
                prompt=q.prompt,
                options=json.loads(q.options_json) if q.options_json else None,
                difficulty=q.difficulty,
                source_document_id=q.source_document_id,
                source_document_title=q.source_document_title,
                source_page=q.source_page,
                order_index=q.order_index,
            )
            for q in quiz.questions
        ],
    )


def _serialize_attempt(attempt: QuizAttempt) -> QuizAttemptResponse:
    results = []
    ordered_subs = sorted(
        attempt.submissions, key=lambda s: s.question.order_index if s.question else 0
    )
    for sub in ordered_subs:
        q = sub.question
        results.append(
            EvaluatedAnswerResponse(
                question_id=sub.question_id,
                question_type=q.question_type,
                topic=q.topic,
                prompt=q.prompt,
                options=json.loads(q.options_json) if q.options_json else None,
                submitted_answer=sub.submitted_answer,
                correct_answer=q.answer,
                explanation=q.explanation,
                is_correct=sub.is_correct,
                awarded_score=sub.awarded_score,
                feedback=sub.feedback,
                what_was_correct=sub.what_was_correct,
                what_is_missing=sub.what_is_missing,
                suggested_correction=sub.suggested_correction,
                is_model_graded=sub.is_model_graded,
                source_document_title=q.source_document_title,
                source_page=q.source_page,
            )
        )
    return QuizAttemptResponse(
        id=attempt.id,
        quiz_id=attempt.quiz_id,
        quiz_title=attempt.quiz.title if attempt.quiz else "Quiz",
        started_at=attempt.started_at,
        completed_at=attempt.completed_at,
        score=attempt.score,
        correct_count=attempt.correct_count,
        total_questions=attempt.total_questions,
        results=results,
    )


@router.post("/generate", response_model=QuizResponse, status_code=status.HTTP_201_CREATED)
def generate_quiz(
    req: QuizGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    quiz_service: QuizService = Depends(get_quiz_service),
) -> QuizResponse:
    quiz = quiz_service.generate_quiz(
        db,
        user_id=current_user.id,
        document_ids=req.resolved_document_ids() or None,
        topic=req.topic,
        title=req.title,
        question_count=req.question_count,
        difficulty=req.difficulty,
        include_short_answer=req.include_short_answer,
    )
    return _serialize_quiz(quiz)


@router.get("", response_model=list[QuizSummaryResponse])
def list_quizzes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[QuizSummaryResponse]:
    quizzes = (
        db.query(Quiz)
        .options(joinedload(Quiz.attempts))
        .filter(Quiz.user_id == current_user.id)
        .order_by(Quiz.created_at.desc())
        .all()
    )
    return [
        QuizSummaryResponse(
            id=q.id,
            title=q.title,
            difficulty=q.difficulty,
            question_count=q.question_count,
            document_id=q.document_id,
            attempt_count=len(q.attempts),
            best_score=max((a.score for a in q.attempts), default=None),
            provider_used=q.provider_used,
            created_at=q.created_at,
        )
        for q in quizzes
    ]


# Register /attempts BEFORE /{quiz_id} so static path matches first
@router.get("/attempts", response_model=list[QuizAttemptSummaryResponse])
def list_attempts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[QuizAttemptSummaryResponse]:
    attempts = (
        db.query(QuizAttempt)
        .options(joinedload(QuizAttempt.quiz))
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.completed_at.desc())
        .all()
    )
    return [
        QuizAttemptSummaryResponse(
            id=a.id,
            quiz_id=a.quiz_id,
            quiz_title=a.quiz.title if a.quiz else "Quiz",
            score=a.score,
            correct_count=a.correct_count,
            total_questions=a.total_questions,
            completed_at=a.completed_at,
        )
        for a in attempts
    ]


@router.get("/attempts/{attempt_id}", response_model=QuizAttemptResponse)
def get_attempt(
    attempt_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuizAttemptResponse:
    attempt = (
        db.query(QuizAttempt)
        .options(joinedload(QuizAttempt.quiz), joinedload(QuizAttempt.submissions))
        .filter(QuizAttempt.id == attempt_id, QuizAttempt.user_id == current_user.id)
        .first()
    )
    if attempt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attempt not found.")
    return _serialize_attempt(attempt)


@router.get("/{quiz_id}", response_model=QuizResponse)
def get_quiz(
    quiz_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuizResponse:
    quiz = (
        db.query(Quiz)
        .options(joinedload(Quiz.questions))
        .filter(Quiz.id == quiz_id, Quiz.user_id == current_user.id)
        .first()
    )
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found.")
    return _serialize_quiz(quiz)


@router.post("/{quiz_id}/submit", response_model=QuizAttemptResponse)
def submit_quiz(
    quiz_id: str,
    req: QuizSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    quiz_service: QuizService = Depends(get_quiz_service),
) -> QuizAttemptResponse:
    attempt = quiz_service.submit_attempt(
        db,
        user_id=current_user.id,
        quiz_id=quiz_id,
        answers=req.answers,
    )
    return _serialize_attempt(attempt)


@router.delete("/{quiz_id}")
def delete_quiz(
    quiz_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    quiz = (
        db.query(Quiz)
        .filter(Quiz.id == quiz_id, Quiz.user_id == current_user.id)
        .first()
    )
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found.")
    db.delete(quiz)
    db.commit()
    return {"message": "Quiz deleted.", "quiz_id": quiz_id}
