"""Progress analytics and evidence-backed weak-topic detection service."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.db.models import AnswerSubmission, Document, Question, Quiz, QuizAttempt
from app.schemas.schemas import (
    ProgressSummaryResponse,
    ProgressTrendPoint,
    QuizAttemptSummaryResponse,
    TopicPerformance,
)


class ProgressService:
    """Aggregates quiz attempts by topic using accuracy, attempt count, and recency."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def get_summary(self, db: Session, *, user_id: str) -> ProgressSummaryResponse:
        min_attempts = self.settings.min_attempts_for_weak_topic
        threshold_pct = round(self.settings.weak_topic_accuracy_threshold * 100.0, 1)

        total_documents = db.query(Document).filter(Document.user_id == user_id).count()
        completed_documents = (
            db.query(Document)
            .filter(Document.user_id == user_id, Document.status == "completed")
            .count()
        )
        total_quizzes = db.query(Quiz).filter(Quiz.user_id == user_id).count()

        attempts = (
            db.query(QuizAttempt)
            .options(joinedload(QuizAttempt.quiz))
            .filter(QuizAttempt.user_id == user_id)
            .order_by(QuizAttempt.completed_at.asc())
            .all()
        )

        # Pull all submissions joined with their questions
        rows = (
            db.query(AnswerSubmission, Question, QuizAttempt)
            .join(QuizAttempt, AnswerSubmission.attempt_id == QuizAttempt.id)
            .join(Question, AnswerSubmission.question_id == Question.id)
            .filter(QuizAttempt.user_id == user_id)
            .order_by(QuizAttempt.completed_at.asc())
            .all()
        )

        topic_buckets: dict[str, list[tuple[float, datetime]]] = defaultdict(list)
        total_awarded = 0.0
        for sub, q, att in rows:
            topic_name = q.topic.strip() or "General"
            topic_buckets[topic_name].append((float(sub.awarded_score), att.completed_at))
            total_awarded += float(sub.awarded_score)

        topics: list[TopicPerformance] = []
        for topic_name, entries in topic_buckets.items():
            count = len(entries)
            correct_eq = round(sum(score for score, _ in entries), 2)
            accuracy_pct = round((correct_eq / count) * 100.0, 1) if count else 0.0
            last_dt = max(dt for _, dt in entries) if entries else None

            # Recency: average over last 5 attempts on this topic
            recent_slice = entries[-5:]
            recent_acc = round(
                (sum(score for score, _ in recent_slice) / len(recent_slice)) * 100.0, 1
            )

            # Blueprint rule: never flag a topic weak based on a single question
            if count < min_attempts:
                is_weak = False
                status_label = "insufficient_data"
                evidence = (
                    f"{count}/{min_attempts} minimum attempts recorded "
                    f"({accuracy_pct:.0f}% so far — keep practicing to confirm)"
                )
            elif accuracy_pct < threshold_pct:
                is_weak = True
                status_label = "needs_revision"
                evidence = (
                    f"{correct_eq:g}/{count} correct ({accuracy_pct:.0f}% accuracy, "
                    f"below {threshold_pct:.0f}% threshold; recent: {recent_acc:.0f}%)"
                )
            elif accuracy_pct < 80.0:
                is_weak = False
                status_label = "developing"
                evidence = (
                    f"{correct_eq:g}/{count} correct ({accuracy_pct:.0f}% accuracy; "
                    f"recent: {recent_acc:.0f}%)"
                )
            else:
                is_weak = False
                status_label = "strong"
                evidence = (
                    f"{correct_eq:g}/{count} correct ({accuracy_pct:.0f}% accuracy; "
                    f"recent: {recent_acc:.0f}%)"
                )

            topics.append(
                TopicPerformance(
                    topic=topic_name,
                    attempts=count,
                    correct_equivalent=correct_eq,
                    accuracy_pct=accuracy_pct,
                    recent_accuracy_pct=recent_acc,
                    last_attempted_at=last_dt,
                    is_weak=is_weak,
                    status_label=status_label,
                    evidence=evidence,
                )
            )

        # Sort weak topics first, then lowest accuracy
        topics.sort(key=lambda t: (not t.is_weak, t.accuracy_pct, -t.attempts))
        weak_topics = [t for t in topics if t.is_weak]

        total_questions_answered = len(rows)
        overall_accuracy_pct = (
            round((total_awarded / total_questions_answered) * 100.0, 1)
            if total_questions_answered
            else 0.0
        )
        avg_quiz_score = (
            round(sum(a.score for a in attempts) / len(attempts), 1) if attempts else 0.0
        )

        recent_trends = [
            ProgressTrendPoint(
                date=a.completed_at.strftime("%Y-%m-%d %H:%M"),
                score=a.score,
                quiz_title=a.quiz.title if a.quiz else "Quiz",
            )
            for a in attempts[-15:]
        ]

        recent_attempts = [
            QuizAttemptSummaryResponse(
                id=a.id,
                quiz_id=a.quiz_id,
                quiz_title=a.quiz.title if a.quiz else "Quiz",
                score=a.score,
                correct_count=a.correct_count,
                total_questions=a.total_questions,
                completed_at=a.completed_at,
            )
            for a in reversed(attempts[-10:])
        ]

        return ProgressSummaryResponse(
            total_documents=total_documents,
            completed_documents=completed_documents,
            total_quizzes=total_quizzes,
            total_attempts=len(attempts),
            total_questions_answered=total_questions_answered,
            overall_accuracy_pct=overall_accuracy_pct,
            average_quiz_score_pct=avg_quiz_score,
            weak_topic_rule=(
                f"A topic is flagged as needing revision only after at least "
                f"{min_attempts} answered questions with accuracy below {threshold_pct:.0f}%."
            ),
            weak_topics=weak_topics,
            topics=topics,
            recent_trends=recent_trends,
            recent_attempts=recent_attempts,
        )
