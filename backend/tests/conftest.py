"""Shared pytest fixtures with isolated DB, upload storage, and vector store."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

# Ensure backend package root is importable
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ["ENVIRONMENT"] = "testing"
os.environ["SEED_DEMO_USER"] = "false"
os.environ["AI_PROVIDER"] = "local"
os.environ["EMBEDDING_PROVIDER"] = "local"
os.environ["VECTOR_STORE_BACKEND"] = "local"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-32chars!"

from app.api.deps import (
    get_chat_service,
    get_document_service,
    get_planner_service,
    get_progress_service,
    get_quiz_service,
    get_workflow_service,
)
from app.core.config import Settings, get_settings
from app.db.base import Base, create_db_engine, get_db
from app.main import create_app
from app.services.chat_service import ChatService
from app.services.document_service import DocumentService
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService
from app.services.planner_service import PlannerService
from app.services.progress_service import ProgressService
from app.services.quiz_service import QuizService
from app.services.retrieval_service import RetrievalService
from app.services.vector_store import LocalPersistentVectorStore, clear_vector_store_cache
from app.services.workflow_service import WorkflowService


def make_pdf_bytes(pages: list[str], *, header: str | None = None, footer: str | None = None) -> bytes:
    """Create a real in-memory PDF with PyMuPDF for testing."""
    doc = pymupdf.open()
    for page_text in pages:
        page = doc.new_page(width=595, height=842)
        parts = []
        if header:
            parts.append(header)
        parts.append(page_text)
        if footer:
            parts.append(footer)
        combined = "\n\n".join(parts)
        page.insert_textbox(pymupdf.Rect(50, 50, 545, 792), combined, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def make_blank_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def test_env(tmp_path: Path):
    clear_vector_store_cache()
    db_path = tmp_path / "test.db"
    storage_dir = tmp_path / "uploads"
    vector_dir = tmp_path / "vectors"

    settings = Settings(
        environment="testing",
        secret_key="test-secret-key-for-pytest-only-32chars!",
        database_url=f"sqlite:///{db_path.as_posix()}",
        storage_dir=str(storage_dir),
        chroma_persist_dir=str(vector_dir),
        max_upload_size_mb=1,
        chunk_size=500,
        chunk_overlap=80,
        rag_top_k=4,
        min_similarity_score=0.18,
        min_attempts_for_weak_topic=3,
        weak_topic_accuracy_threshold=0.65,
        ai_provider="local",
        embedding_provider="local",
        vector_store_backend="local",
        seed_demo_user=False,
    )

    eng = create_db_engine(settings.resolved_database_url())
    Base.metadata.create_all(bind=eng)
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)

    vector_store = LocalPersistentVectorStore(vector_dir)
    embedding_service = EmbeddingService(settings)
    llm_service = LLMService(settings)
    doc_service = DocumentService(settings, embedding_service, vector_store)
    retrieval_service = RetrievalService(settings, embedding_service, vector_store)
    chat_service = ChatService(settings, retrieval_service, llm_service)
    quiz_service = QuizService(settings, retrieval_service, llm_service)
    progress_service = ProgressService(settings)
    planner_service = PlannerService(settings, progress_service)
    workflow_service = WorkflowService(
        settings, chat_service, quiz_service, progress_service, planner_service
    )

    app = create_app()

    def _override_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_document_service] = lambda: doc_service
    app.dependency_overrides[get_chat_service] = lambda: chat_service
    app.dependency_overrides[get_quiz_service] = lambda: quiz_service
    app.dependency_overrides[get_progress_service] = lambda: progress_service
    app.dependency_overrides[get_planner_service] = lambda: planner_service
    app.dependency_overrides[get_workflow_service] = lambda: workflow_service

    with TestClient(app) as client:
        yield {
            "client": client,
            "settings": settings,
            "session_factory": TestSessionLocal,
            "vector_store": vector_store,
            "llm_service": llm_service,
            "quiz_service": quiz_service,
            "storage_dir": storage_dir,
        }

    eng.dispose()
    clear_vector_store_cache()


def register_and_login(client: TestClient, name: str, email: str, password: str = "StrongPass123!") -> dict:
    resp = client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {
        "user": data["user"],
        "token": data["access_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }
