"""FastAPI application entrypoint for AI Study Assistant."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import assistant, auth, chat, documents, progress, quizzes, study_plans
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.base import Base, SessionLocal, engine
from app.db import models  # noqa: F401 - register all ORM tables
from app.db.models import User
from app.services.vector_store import get_vector_store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


def _seed_demo_user_if_enabled() -> None:
    settings = get_settings()
    if not settings.seed_demo_user or settings.environment == "production":
        return
    db = SessionLocal()
    try:
        email = settings.demo_user_email.strip().lower()
        existing = db.query(User).filter(User.email == email).first()
        if existing is None:
            user = User(
                name="Demo Student",
                email=email,
                password_hash=hash_password(settings.demo_user_password),
            )
            db.add(user)
            db.commit()
            logger.info("Seeded local demo user: %s", email)
    except Exception as exc:
        db.rollback()
        logger.warning("Could not seed demo user: %s", exc)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _seed_demo_user_if_enabled()
    settings = get_settings()
    store = get_vector_store(settings)
    logger.info(
        "AI Study Assistant ready | env=%s | ai=%s | embeddings=%s | vector_store=%s",
        settings.environment,
        settings.effective_ai_provider(),
        settings.effective_embedding_provider(),
        store.backend_name,
    )
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description=(
            "Personal AI tutor grounded in uploaded PDFs: JWT auth, PyMuPDF extraction, "
            "vector retrieval, RAG chat with page citations, quizzes, progress analytics, "
            "rule-based study plans, and controlled workflow routing."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(auth.router)
    application.include_router(documents.router)
    application.include_router(chat.router)
    application.include_router(quizzes.router)
    application.include_router(progress.router)
    application.include_router(study_plans.router)
    application.include_router(assistant.router)

    @application.get("/api/health", tags=["Health"])
    def health_check() -> dict:
        cfg = get_settings()
        db_ok = False
        db_dialect = engine.dialect.name
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            db_ok = True
        except Exception as exc:
            logger.error("Database health check failed: %s", exc)

        store = get_vector_store(cfg)
        return {
            "status": "online" if db_ok else "degraded",
            "app": cfg.app_name,
            "environment": cfg.environment,
            "database": {"ok": db_ok, "dialect": db_dialect},
            "vector_store": store.backend_name,
            "privacy": cfg.privacy_disclosure(),
            "limits": {
                "max_upload_size_mb": cfg.max_upload_size_mb,
                "rag_top_k": cfg.rag_top_k,
                "min_attempts_for_weak_topic": cfg.min_attempts_for_weak_topic,
            },
        }

    return application


app = create_app()
