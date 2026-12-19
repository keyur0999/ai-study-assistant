"""Application configuration loaded from environment variables."""

from __future__ import annotations

import logging
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# Project root: .../ai-study-assistant/
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent

_PLACEHOLDER_SECRETS = {
    "",
    "replace-with-a-long-random-secret-key",
    "changeme",
    "secret",
}
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(48)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AI Study Assistant"
    environment: Literal["development", "testing", "production"] = "development"
    debug: bool = False

    # Auth / Security
    secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    # Database: PostgreSQL in production; defaults to local SQLite file if unset
    database_url: str = ""

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Storage & processing limits
    storage_dir: str = "./storage/uploads"
    chroma_persist_dir: str = "./storage/chroma_db"
    max_upload_size_mb: int = 10
    max_chunks_per_doc: int = 400
    chunk_size: int = 900
    chunk_overlap: int = 150

    # Retrieval & analytics thresholds
    rag_top_k: int = 5
    min_similarity_score: float = 0.18
    min_attempts_for_weak_topic: int = 3
    weak_topic_accuracy_threshold: float = 0.65

    # AI & embedding providers
    ai_provider: Literal["auto", "gemini", "openai", "local"] = "auto"
    embedding_provider: Literal["auto", "gemini", "openai", "local"] = "auto"
    vector_store_backend: Literal["auto", "chroma", "local"] = "auto"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    # Optional dev seed user
    seed_demo_user: bool = True
    demo_user_email: str = "student@example.com"
    demo_user_password: str = "DemoPass123!"

    @field_validator("chunk_overlap")
    @classmethod
    def validate_overlap(cls, value: int) -> int:
        if value < 0:
            raise ValueError("chunk_overlap must be non-negative")
        return value

    def resolved_secret_key(self) -> str:
        raw = self.secret_key.strip()
        if raw and raw.lower() not in _PLACEHOLDER_SECRETS:
            return raw
        if self.environment == "production":
            raise RuntimeError(
                "SECRET_KEY must be set to a strong random value in production."
            )
        logger.warning(
            "Using ephemeral development SECRET_KEY; set SECRET_KEY in .env for persistent tokens."
        )
        return _EPHEMERAL_DEV_SECRET

    def resolved_database_url(self) -> str:
        if self.database_url.strip():
            return self.database_url.strip()
        db_path = PROJECT_ROOT / "storage" / "ai_study_assistant.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.as_posix()}"

    def resolved_storage_dir(self) -> Path:
        path = Path(self.storage_dir)
        if not path.is_absolute():
            path = (PROJECT_ROOT / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    def resolved_chroma_dir(self) -> Path:
        path = Path(self.chroma_persist_dir)
        if not path.is_absolute():
            path = (PROJECT_ROOT / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["http://localhost:5173"]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    def effective_ai_provider(self) -> Literal["gemini", "openai", "local"]:
        if self.ai_provider == "gemini" and self.gemini_api_key.strip():
            return "gemini"
        if self.ai_provider == "openai" and self.openai_api_key.strip():
            return "openai"
        if self.ai_provider == "local":
            return "local"
        if self.ai_provider == "auto":
            if self.gemini_api_key.strip():
                return "gemini"
            if self.openai_api_key.strip():
                return "openai"
        return "local"

    def effective_embedding_provider(self) -> Literal["gemini", "openai", "local"]:
        if self.embedding_provider == "gemini" and self.gemini_api_key.strip():
            return "gemini"
        if self.embedding_provider == "openai" and self.openai_api_key.strip():
            return "openai"
        if self.embedding_provider == "local":
            return "local"
        if self.embedding_provider == "auto":
            if self.gemini_api_key.strip():
                return "gemini"
            if self.openai_api_key.strip():
                return "openai"
        return "local"

    def privacy_disclosure(self) -> dict[str, str]:
        ai = self.effective_ai_provider()
        emb = self.effective_embedding_provider()
        if ai == "gemini" or emb == "gemini":
            external = "Google Gemini API"
        elif ai == "openai" or emb == "openai":
            external = "OpenAI API"
        else:
            external = "None (local offline processing)"
        return {
            "ai_provider": ai,
            "embedding_provider": emb,
            "external_data_processor": external,
            "notice": (
                f"Prompts and retrieved document excerpts are sent to {external}."
                if external != "None (local offline processing)"
                else "Running in local offline mode. Uploaded documents and questions do not leave this machine."
            ),
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
