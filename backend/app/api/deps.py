"""Shared FastAPI dependencies for auth, database sessions, and services."""

from __future__ import annotations

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.base import get_db
from app.db.models import User
from app.services.chat_service import ChatService
from app.services.document_service import DocumentService
from app.services.planner_service import PlannerService
from app.services.progress_service import ProgressService
from app.services.quiz_service import QuizService
from app.services.workflow_service import WorkflowService

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)


def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate Bearer JWT token and return the authenticated user record."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        if not user_id:
            raise ValueError("Missing token subject.")
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == str(user_id)).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_document_service() -> DocumentService:
    return DocumentService()


def get_chat_service() -> ChatService:
    return ChatService()


def get_quiz_service() -> QuizService:
    return QuizService()


def get_progress_service() -> ProgressService:
    return ProgressService()


def get_planner_service() -> PlannerService:
    return PlannerService()


def get_workflow_service() -> WorkflowService:
    return WorkflowService()
