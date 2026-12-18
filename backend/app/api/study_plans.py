"""Personalized study plan routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_planner_service
from app.db.base import get_db
from app.db.models import StudyPlan, User
from app.schemas.schemas import (
    StudyPlanCreateRequest,
    StudyPlanResponse,
    StudyPlanTaskResponse,
    StudyPlanTaskUpdateRequest,
)
from app.services.planner_service import PlannerService

router = APIRouter(prefix="/api/study-plans", tags=["Study Plans"])


def _serialize_plan(plan: StudyPlan) -> StudyPlanResponse:
    tasks = sorted(plan.tasks, key=lambda t: (t.due_date, 0 if t.priority == "high" else 1))
    completed = sum(1 for t in tasks if t.status == "completed")
    return StudyPlanResponse(
        id=plan.id,
        title=plan.title,
        start_date=plan.start_date,
        end_date=plan.end_date,
        daily_minutes=plan.daily_minutes,
        status=plan.status,
        notes=plan.notes,
        created_at=plan.created_at,
        completed_tasks=completed,
        total_tasks=len(tasks),
        tasks=[StudyPlanTaskResponse.model_validate(t) for t in tasks],
    )


@router.post("", response_model=StudyPlanResponse, status_code=status.HTTP_201_CREATED)
def create_study_plan(
    req: StudyPlanCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    planner_service: PlannerService = Depends(get_planner_service),
) -> StudyPlanResponse:
    plan = planner_service.create_plan(db, user_id=current_user.id, req=req)
    return _serialize_plan(plan)


@router.get("", response_model=list[StudyPlanResponse])
def list_study_plans(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[StudyPlanResponse]:
    plans = (
        db.query(StudyPlan)
        .options(joinedload(StudyPlan.tasks))
        .filter(StudyPlan.user_id == current_user.id)
        .order_by(StudyPlan.created_at.desc())
        .all()
    )
    return [_serialize_plan(p) for p in plans]


@router.get("/{plan_id}", response_model=StudyPlanResponse)
def get_study_plan(
    plan_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StudyPlanResponse:
    plan = (
        db.query(StudyPlan)
        .options(joinedload(StudyPlan.tasks))
        .filter(StudyPlan.id == plan_id, StudyPlan.user_id == current_user.id)
        .first()
    )
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study plan not found.")
    return _serialize_plan(plan)


@router.patch("/{plan_id}/tasks/{task_id}", response_model=StudyPlanTaskResponse)
def update_task_status(
    plan_id: str,
    task_id: str,
    req: StudyPlanTaskUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    planner_service: PlannerService = Depends(get_planner_service),
) -> StudyPlanTaskResponse:
    task = planner_service.update_task_status(
        db,
        user_id=current_user.id,
        plan_id=plan_id,
        task_id=task_id,
        new_status=req.status,
    )
    return StudyPlanTaskResponse.model_validate(task)


@router.delete("/{plan_id}")
def delete_study_plan(
    plan_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    plan = (
        db.query(StudyPlan)
        .filter(StudyPlan.id == plan_id, StudyPlan.user_id == current_user.id)
        .first()
    )
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study plan not found.")
    db.delete(plan)
    db.commit()
    return {"message": "Study plan deleted.", "plan_id": plan_id}
