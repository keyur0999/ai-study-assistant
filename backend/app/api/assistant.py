"""Stage 5 controlled workflow router endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_workflow_service
from app.db.base import get_db
from app.db.models import User
from app.schemas.schemas import AssistantRouteRequest, AssistantRouteResponse
from app.services.workflow_service import WorkflowService

router = APIRouter(prefix="/api/assistant", tags=["Assistant Workflow"])


@router.post("/route", response_model=AssistantRouteResponse)
def route_request(
    req: AssistantRouteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    workflow_service: WorkflowService = Depends(get_workflow_service),
) -> AssistantRouteResponse:
    return workflow_service.run(db, user_id=current_user.id, req=req)
