"""Progress analytics and weak-topic detection routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_progress_service
from app.db.base import get_db
from app.db.models import User
from app.schemas.schemas import ProgressSummaryResponse
from app.services.progress_service import ProgressService

router = APIRouter(prefix="/api/progress", tags=["Progress"])


@router.get("/summary", response_model=ProgressSummaryResponse)
def get_progress_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    progress_service: ProgressService = Depends(get_progress_service),
) -> ProgressSummaryResponse:
    return progress_service.get_summary(db, user_id=current_user.id)
