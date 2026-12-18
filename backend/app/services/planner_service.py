"""Transparent, rule-based personalized study planner service."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import StudyPlan, StudyPlanTask
from app.schemas.schemas import StudyPlanCreateRequest
from app.services.progress_service import ProgressService


@dataclass
class _CandidateTopic:
    topic: str
    priority: str  # "high" | "medium" | "low"
    priority_weight: int
    estimated_minutes: int
    deadline: date | None
    rationale: str


class PlannerService:
    """Turns weak topics, deadlines, daily study time, and importance into a schedule."""

    def __init__(
        self,
        settings: Settings | None = None,
        progress_service: ProgressService | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.progress_service = progress_service or ProgressService(self.settings)

    def create_plan(
        self,
        db: Session,
        *,
        user_id: str,
        req: StudyPlanCreateRequest,
    ) -> StudyPlan:
        start = req.start_date or date.today()
        default_end = start + timedelta(days=6)
        end = req.end_date or default_end

        candidates: dict[str, _CandidateTopic] = {}
        importance_weight = {"high": 3, "medium": 2, "low": 1}

        # 1. Include weak / developing topics detected from real progress data
        if req.include_weak_topics:
            summary = self.progress_service.get_summary(db, user_id=user_id)
            for tp in summary.topics:
                if tp.is_weak:
                    key = tp.topic.lower()
                    candidates[key] = _CandidateTopic(
                        topic=tp.topic,
                        priority="high",
                        priority_weight=4,
                        estimated_minutes=45,
                        deadline=None,
                        rationale=f"Flagged weak from quiz evidence: {tp.evidence}.",
                    )
                elif tp.status_label == "developing":
                    key = tp.topic.lower()
                    candidates[key] = _CandidateTopic(
                        topic=tp.topic,
                        priority="medium",
                        priority_weight=2,
                        estimated_minutes=30,
                        deadline=None,
                        rationale=f"Developing topic from quiz data: {tp.evidence}.",
                    )

        # 2. Merge user-specified topics, deadlines, and importance ratings
        for item in req.topics:
            topic_clean = item.topic.strip()
            key = topic_clean.lower()
            w = importance_weight[item.importance]
            if key in candidates:
                existing = candidates[key]
                existing.priority_weight += w
                existing.deadline = item.deadline or existing.deadline
                existing.priority = "high" if existing.priority_weight >= 4 else "medium"
                existing.estimated_minutes = max(existing.estimated_minutes, 30 + (w - 1) * 15)
                if item.deadline:
                    existing.rationale += f" Deadline set to {item.deadline.isoformat()} ({item.importance} importance)."
            else:
                if item.deadline and item.deadline > end:
                    end = item.deadline
                priority = "high" if item.importance == "high" else ("medium" if item.importance == "medium" else "low")
                candidates[key] = _CandidateTopic(
                    topic=topic_clean,
                    priority=priority,
                    priority_weight=w,
                    estimated_minutes=25 + w * 10,
                    deadline=item.deadline,
                    rationale=f"Added manually ({item.importance} importance"
                    + (f", due {item.deadline.isoformat()}" if item.deadline else "")
                    + ").",
                )

        if not candidates:
            # Helpful starter plan when user has neither quiz history nor custom topics yet
            candidates["uploaded notes review"] = _CandidateTopic(
                topic="Uploaded Notes Review",
                priority="medium",
                priority_weight=2,
                estimated_minutes=min(req.daily_minutes, 30),
                deadline=None,
                rationale="Starter task: upload a PDF and review key definitions.",
            )
            candidates["baseline practice quiz"] = _CandidateTopic(
                topic="Baseline Practice Quiz",
                priority="medium",
                priority_weight=2,
                estimated_minutes=min(req.daily_minutes, 30),
                deadline=None,
                rationale="Starter task: take a short quiz so the app can detect weak topics.",
            )

        # Sort by nearest deadline, then highest priority weight
        ordered = sorted(
            candidates.values(),
            key=lambda c: (
                c.deadline if c.deadline is not None else date.max,
                -c.priority_weight,
                c.topic.lower(),
            ),
        )

        # Build concrete revision tasks (review + practice quiz for high-priority topics)
        raw_tasks: list[tuple[_CandidateTopic, str, int]] = []
        for cand in ordered:
            review_mins = min(req.daily_minutes, max(15, cand.estimated_minutes))
            raw_tasks.append(
                (
                    cand,
                    f"Review {cand.topic} notes and ask clarifying RAG questions on tricky passages.",
                    review_mins,
                )
            )
            if cand.priority == "high":
                quiz_mins = min(req.daily_minutes, 25)
                raw_tasks.append(
                    (
                        cand,
                        f"Take a focused practice quiz on {cand.topic} and review explanations for mistakes.",
                        quiz_mins,
                    )
                )

        # 3. Assign tasks across days respecting daily_minutes capacity & deadlines
        num_days = max(1, (end - start).days + 1)
        day_minutes_used: list[int] = [0] * num_days
        scheduled_tasks: list[StudyPlanTask] = []

        for cand, desc, mins in raw_tasks:
            max_day_idx = num_days - 1
            if cand.deadline is not None:
                delta = (cand.deadline - start).days
                max_day_idx = max(0, min(max_day_idx, delta))

            # Pick the earliest day with room before the deadline; else day with lowest load
            chosen_idx = None
            for idx in range(max_day_idx + 1):
                if day_minutes_used[idx] + mins <= req.daily_minutes:
                    chosen_idx = idx
                    break
            if chosen_idx is None:
                chosen_idx = min(range(max_day_idx + 1), key=lambda i: day_minutes_used[i])

            day_minutes_used[chosen_idx] += mins
            due = start + timedelta(days=chosen_idx)
            scheduled_tasks.append(
                StudyPlanTask(
                    topic=cand.topic,
                    task_description=desc,
                    priority=cand.priority,
                    estimated_minutes=mins,
                    due_date=due,
                    rationale=cand.rationale,
                    status="pending",
                )
            )

        notes = (
            f"Rule-based schedule generated using {req.daily_minutes} min/day budget "
            f"across {len(ordered)} topic(s). High-priority and weak topics receive both "
            f"review and practice quiz blocks."
        )

        plan = StudyPlan(
            user_id=user_id,
            title=req.title.strip(),
            start_date=start,
            end_date=end,
            daily_minutes=req.daily_minutes,
            status="active",
            notes=notes,
        )
        db.add(plan)
        db.flush()

        for task in scheduled_tasks:
            task.plan_id = plan.id
            db.add(task)

        db.commit()
        db.refresh(plan)
        return plan

    def update_task_status(
        self,
        db: Session,
        *,
        user_id: str,
        plan_id: str,
        task_id: str,
        new_status: str,
    ) -> StudyPlanTask:
        plan = (
            db.query(StudyPlan)
            .filter(StudyPlan.id == plan_id, StudyPlan.user_id == user_id)
            .first()
        )
        if plan is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study plan not found.")

        task = (
            db.query(StudyPlanTask)
            .filter(StudyPlanTask.id == task_id, StudyPlanTask.plan_id == plan.id)
            .first()
        )
        if task is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")

        task.status = new_status
        db.commit()
        db.refresh(task)

        # Auto-mark plan completed when all tasks are done
        all_tasks = db.query(StudyPlanTask).filter(StudyPlanTask.plan_id == plan.id).all()
        if all_tasks and all(t.status == "completed" for t in all_tasks):
            plan.status = "completed"
        elif plan.status == "completed":
            plan.status = "active"
        db.commit()
        db.refresh(task)
        return task
