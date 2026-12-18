"""Pydantic v2 schemas for API requests, responses, and LLM output validation."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Auth & Users
# ---------------------------------------------------------------------------

class UserRegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=72)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name cannot be blank.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# ---------------------------------------------------------------------------
# Documents & Chunks
# ---------------------------------------------------------------------------

class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    file_size_bytes: int
    content_type: str
    status: Literal["queued", "processing", "completed", "failed"]
    error_message: Optional[str] = None
    page_count: int
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    documents: list[DocumentResponse]
    total: int


class DocumentChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    chunk_index: int
    page_number: int
    text: str
    vector_id: str
    token_count: int


class DocumentDetailResponse(DocumentResponse):
    chunks_preview: list[DocumentChunkResponse] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# RAG Chat & Conversations
# ---------------------------------------------------------------------------

class Citation(BaseModel):
    index: int
    document_id: str
    document_title: str
    page_number: int
    chunk_index: int
    excerpt: str
    score: float


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    document_ids: list[str] = Field(default_factory=list)
    conversation_id: Optional[str] = None
    difficulty_level: Literal["beginner", "intermediate", "advanced"] = "intermediate"

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question cannot be empty.")
        return cleaned


class ChatResponse(BaseModel):
    conversation_id: str
    conversation_title: str
    user_message_id: str
    assistant_message_id: str
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    insufficient_context: bool = False
    provider_used: str
    retrieved_chunks: int = 0


class MessageResponse(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation] = Field(default_factory=list)
    insufficient_context: bool = False
    provider_used: Optional[str] = None
    created_at: datetime


class ConversationSummaryResponse(BaseModel):
    id: str
    title: str
    document_ids: list[str] = Field(default_factory=list)
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(BaseModel):
    id: str
    title: str
    document_ids: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    messages: list[MessageResponse] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Quiz Generation & Evaluation (with strict LLM output validation)
# ---------------------------------------------------------------------------

class QuizGenerateRequest(BaseModel):
    document_ids: list[str] = Field(default_factory=list)
    document_id: Optional[str] = None
    topic: Optional[str] = Field(default=None, max_length=120)
    title: Optional[str] = Field(default=None, max_length=200)
    question_count: int = Field(default=5, ge=1, le=20)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    include_short_answer: bool = True

    def resolved_document_ids(self) -> list[str]:
        ids = [d for d in self.document_ids if d]
        if self.document_id and self.document_id not in ids:
            ids.append(self.document_id)
        return ids


class GeneratedQuestionSchema(BaseModel):
    """Strict validator applied to every LLM-generated question before persistence."""

    question_type: Literal["mcq", "short_answer"]
    topic: str = Field(..., min_length=2, max_length=120)
    prompt: str = Field(..., min_length=8, max_length=1500)
    options: Optional[list[str]] = None
    answer: str = Field(..., min_length=1, max_length=1000)
    explanation: str = Field(..., min_length=5, max_length=2000)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    citation_index: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def validate_mcq_options(self) -> "GeneratedQuestionSchema":
        if self.question_type == "mcq":
            if not self.options or len(self.options) < 3 or len(self.options) > 5:
                raise ValueError("MCQ questions must provide 3 to 5 answer options.")
            cleaned_options = [opt.strip() for opt in self.options if opt and opt.strip()]
            if len(cleaned_options) < 3:
                raise ValueError("MCQ options cannot be blank.")
            self.options = cleaned_options
            normalized_ans = self.answer.strip()
            if normalized_ans not in cleaned_options:
                # Allow matching case-insensitively or by option letter (A/B/C/D)
                lower_map = {opt.lower(): opt for opt in cleaned_options}
                if normalized_ans.lower() in lower_map:
                    self.answer = lower_map[normalized_ans.lower()]
                elif len(normalized_ans) == 1 and normalized_ans.upper() in "ABCDE":
                    idx = ord(normalized_ans.upper()) - ord("A")
                    if 0 <= idx < len(cleaned_options):
                        self.answer = cleaned_options[idx]
                    else:
                        raise ValueError("MCQ answer letter out of range for options.")
                else:
                    raise ValueError(
                        f"MCQ answer '{self.answer}' must exactly match one of the options."
                    )
        else:
            self.options = None
        return self


class GeneratedQuizSchema(BaseModel):
    questions: list[GeneratedQuestionSchema] = Field(..., min_length=1, max_length=20)


class ShortAnswerEvaluationSchema(BaseModel):
    """Strict validator for model-based short-answer rubric evaluation."""

    score: float = Field(..., ge=0.0, le=1.0)
    what_was_correct: str = Field(..., max_length=1000)
    what_is_missing: str = Field(..., max_length=1000)
    suggested_correction: str = Field(..., max_length=1200)
    feedback: str = Field(..., max_length=1200)


class QuestionPublicResponse(BaseModel):
    """Quiz question returned while taking a quiz (hides correct answer)."""

    id: str
    question_type: Literal["mcq", "short_answer"]
    topic: str
    prompt: str
    options: Optional[list[str]] = None
    difficulty: str
    source_document_id: Optional[str] = None
    source_document_title: Optional[str] = None
    source_page: Optional[int] = None
    order_index: int


class QuizResponse(BaseModel):
    id: str
    title: str
    difficulty: str
    question_count: int
    document_id: Optional[str] = None
    source_doc_ids: list[str] = Field(default_factory=list)
    provider_used: Optional[str] = None
    created_at: datetime
    questions: list[QuestionPublicResponse] = Field(default_factory=list)


class QuizSummaryResponse(BaseModel):
    id: str
    title: str
    difficulty: str
    question_count: int
    document_id: Optional[str] = None
    attempt_count: int = 0
    best_score: Optional[float] = None
    provider_used: Optional[str] = None
    created_at: datetime


class QuizSubmitRequest(BaseModel):
    # Mapping of question_id -> submitted answer text
    answers: dict[str, str] = Field(default_factory=dict)


class EvaluatedAnswerResponse(BaseModel):
    question_id: str
    question_type: str
    topic: str
    prompt: str
    options: Optional[list[str]] = None
    submitted_answer: str
    correct_answer: str
    explanation: str
    is_correct: bool
    awarded_score: float
    feedback: str
    what_was_correct: str
    what_is_missing: str
    suggested_correction: str
    is_model_graded: bool
    source_document_title: Optional[str] = None
    source_page: Optional[int] = None


class QuizAttemptResponse(BaseModel):
    id: str
    quiz_id: str
    quiz_title: str
    started_at: datetime
    completed_at: datetime
    score: float
    correct_count: int
    total_questions: int
    note: str = (
        "Multiple-choice answers are graded deterministically. "
        "Short-answer scores are rubric-based feedback, not high-stakes grades."
    )
    results: list[EvaluatedAnswerResponse] = Field(default_factory=list)


class QuizAttemptSummaryResponse(BaseModel):
    id: str
    quiz_id: str
    quiz_title: str
    score: float
    correct_count: int
    total_questions: int
    completed_at: datetime


# ---------------------------------------------------------------------------
# Progress & Weak-Topic Detection
# ---------------------------------------------------------------------------

class TopicPerformance(BaseModel):
    topic: str
    attempts: int
    correct_equivalent: float
    accuracy_pct: float
    recent_accuracy_pct: Optional[float] = None
    last_attempted_at: Optional[datetime] = None
    is_weak: bool
    status_label: Literal["needs_revision", "developing", "strong", "insufficient_data"]
    evidence: str


class ProgressTrendPoint(BaseModel):
    date: str
    score: float
    quiz_title: str


class ProgressSummaryResponse(BaseModel):
    total_documents: int
    completed_documents: int
    total_quizzes: int
    total_attempts: int
    total_questions_answered: int
    overall_accuracy_pct: float
    average_quiz_score_pct: float
    weak_topic_rule: str
    weak_topics: list[TopicPerformance] = Field(default_factory=list)
    topics: list[TopicPerformance] = Field(default_factory=list)
    recent_trends: list[ProgressTrendPoint] = Field(default_factory=list)
    recent_attempts: list[QuizAttemptSummaryResponse] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Personalized Study Planner
# ---------------------------------------------------------------------------

class TopicDeadlineInput(BaseModel):
    topic: str = Field(..., min_length=1, max_length=120)
    deadline: Optional[date] = None
    importance: Literal["low", "medium", "high"] = "medium"


class StudyPlanCreateRequest(BaseModel):
    title: str = Field(default="Personalized Revision Plan", min_length=2, max_length=200)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    daily_minutes: int = Field(default=60, ge=15, le=480)
    topics: list[TopicDeadlineInput] = Field(default_factory=list)
    include_weak_topics: bool = True

    @model_validator(mode="after")
    def validate_dates(self) -> "StudyPlanCreateRequest":
        start = self.start_date or date.today()
        if self.end_date is not None and self.end_date < start:
            raise ValueError("end_date cannot be before start_date.")
        return self


class StudyPlanTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    plan_id: str
    topic: str
    task_description: str
    priority: Literal["high", "medium", "low"]
    estimated_minutes: int
    due_date: date
    rationale: str
    status: Literal["pending", "in_progress", "completed"]


class StudyPlanTaskUpdateRequest(BaseModel):
    status: Literal["pending", "in_progress", "completed"]


class StudyPlanResponse(BaseModel):
    id: str
    title: str
    start_date: date
    end_date: date
    daily_minutes: int
    status: str
    notes: str
    created_at: datetime
    completed_tasks: int = 0
    total_tasks: int = 0
    tasks: list[StudyPlanTaskResponse] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Stage 5: Controlled Workflow Router (Agentic Orchestration)
# ---------------------------------------------------------------------------

class AssistantRouteRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    document_ids: list[str] = Field(default_factory=list)
    difficulty_level: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    daily_minutes: int = Field(default=60, ge=15, le=480)
    question_count: int = Field(default=5, ge=1, le=10)


class AssistantTraceStep(BaseModel):
    step: str
    detail: str
    status: Literal["ok", "fallback", "error"] = "ok"


class AssistantRouteResponse(BaseModel):
    capability: Literal["tutor", "quiz", "evaluator", "progress", "planner"]
    engine: str
    summary: str
    payload: dict[str, Any] = Field(default_factory=dict)
    trace: list[AssistantTraceStep] = Field(default_factory=list)
