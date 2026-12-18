"""Controlled multi-step workflow router (Blueprint Stage 5 / Section 13).

Flow: classify request -> route to specialized service -> validate result -> return response.
Uses LangGraph when installed; otherwise executes the same explicit state-graph transitions
directly in Python so there are zero hidden abstractions or fragile dependencies.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Literal, TypedDict

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.schemas.schemas import (
    AssistantRouteRequest,
    AssistantRouteResponse,
    AssistantTraceStep,
    StudyPlanCreateRequest,
)
from app.services.chat_service import ChatService
from app.services.planner_service import PlannerService
from app.services.progress_service import ProgressService
from app.services.quiz_service import QuizService

logger = logging.getLogger(__name__)

Capability = Literal["tutor", "quiz", "evaluator", "progress", "planner"]

_QUIZ_PATTERNS = re.compile(
    r"\b(quiz|test me|practice questions?|mcq|multiple choice|flashcards?|exam prep questions?)\b",
    re.IGNORECASE,
)
_PLAN_PATTERNS = re.compile(
    r"\b(study plan|revision plan|schedule|timetable|roadmap|plan my|how should i revise)\b",
    re.IGNORECASE,
)
_PROGRESS_PATTERNS = re.compile(
    r"\b(progress|weak topics?|accuracy|how am i doing|performance|stats|scores?|analytics)\b",
    re.IGNORECASE,
)
_EVAL_PATTERNS = re.compile(
    r"\b(evaluate|grade my|check my answer|score my|review my answer|is my answer)\b",
    re.IGNORECASE,
)


class WorkflowState(TypedDict, total=False):
    query: str
    capability: Capability
    summary: str
    payload: dict[str, Any]
    trace: list[AssistantTraceStep]


def classify_request(query: str) -> Capability:
    """Deterministic intent classifier routing to the five blueprint capabilities."""
    if _PLAN_PATTERNS.search(query):
        return "planner"
    if _PROGRESS_PATTERNS.search(query):
        return "progress"
    if _QUIZ_PATTERNS.search(query):
        return "quiz"
    if _EVAL_PATTERNS.search(query):
        return "evaluator"
    return "tutor"


class WorkflowService:
    """Coordinates Tutor, Quiz, Evaluator, Progress, and Planner services safely."""

    def __init__(
        self,
        settings: Settings | None = None,
        chat_service: ChatService | None = None,
        quiz_service: QuizService | None = None,
        progress_service: ProgressService | None = None,
        planner_service: PlannerService | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.chat_service = chat_service or ChatService(self.settings)
        self.quiz_service = quiz_service or QuizService(self.settings)
        self.progress_service = progress_service or ProgressService(self.settings)
        self.planner_service = planner_service or PlannerService(self.settings, self.progress_service)

    def run(
        self,
        db: Session,
        *,
        user_id: str,
        req: AssistantRouteRequest,
    ) -> AssistantRouteResponse:
        engine_name = "python-state-graph"
        trace: list[AssistantTraceStep] = []

        # Step 1: Classify
        capability = classify_request(req.query)
        trace.append(
            AssistantTraceStep(
                step="classify",
                detail=f"Classified request as '{capability}' capability.",
                status="ok",
            )
        )

        # Optional LangGraph execution wrapper if langgraph is installed
        def _execute_node(cap: Capability) -> tuple[str, dict[str, Any]]:
            if cap == "progress":
                summary_obj = self.progress_service.get_summary(db, user_id=user_id)
                weak_names = [t.topic for t in summary_obj.weak_topics]
                msg = (
                    f"You have completed {summary_obj.total_attempts} quiz attempt(s) "
                    f"with {summary_obj.overall_accuracy_pct:.1f}% overall accuracy. "
                    + (
                        f"Weak topics needing revision: {', '.join(weak_names)}."
                        if weak_names
                        else "No confirmed weak topics yet (keep practicing to collect evidence)."
                    )
                )
                return msg, summary_obj.model_dump(mode="json")

            if cap == "planner":
                plan = self.planner_service.create_plan(
                    db,
                    user_id=user_id,
                    req=StudyPlanCreateRequest(
                        title="AI-Routed Revision Plan",
                        daily_minutes=req.daily_minutes,
                        include_weak_topics=True,
                    ),
                )
                return (
                    f"Created '{plan.title}' with {len(plan.tasks)} scheduled task(s) "
                    f"from {plan.start_date} to {plan.end_date}.",
                    {
                        "plan_id": plan.id,
                        "title": plan.title,
                        "start_date": plan.start_date.isoformat(),
                        "end_date": plan.end_date.isoformat(),
                        "task_count": len(plan.tasks),
                        "tasks": [
                            {
                                "id": t.id,
                                "topic": t.topic,
                                "priority": t.priority,
                                "due_date": t.due_date.isoformat(),
                                "estimated_minutes": t.estimated_minutes,
                                "task_description": t.task_description,
                            }
                            for t in plan.tasks
                        ],
                    },
                )

            if cap == "quiz":
                quiz = self.quiz_service.generate_quiz(
                    db,
                    user_id=user_id,
                    document_ids=req.document_ids or None,
                    topic=req.query[:80],
                    question_count=req.question_count,
                    difficulty="medium",
                )
                return (
                    f"Generated quiz '{quiz.title}' with {quiz.question_count} validated question(s).",
                    {
                        "quiz_id": quiz.id,
                        "title": quiz.title,
                        "question_count": quiz.question_count,
                        "difficulty": quiz.difficulty,
                    },
                )

            if cap == "evaluator":
                return (
                    "To evaluate answers against your rubric, open a generated quiz and submit "
                    "your response — I'll grade MCQs deterministically and provide structured "
                    "feedback on short answers.",
                    {"hint": "Use /quizzes to take or review graded attempts."},
                )

            # Default: Tutor (grounded RAG chat)
            chat_res = self.chat_service.ask(
                db,
                user_id=user_id,
                question=req.query,
                document_ids=req.document_ids or None,
                difficulty_level=req.difficulty_level,
            )
            return chat_res["answer"], {
                "conversation_id": chat_res["conversation_id"],
                "citations": [c.model_dump() for c in chat_res["citations"]],
                "insufficient_context": chat_res["insufficient_context"],
                "provider_used": chat_res["provider_used"],
            }

        # Step 2: Execute routed capability with error handling
        try:
            try:
                from langgraph.graph import END, StateGraph  # type: ignore

                engine_name = "langgraph"
                graph = StateGraph(WorkflowState)

                def _classify_node(state: WorkflowState) -> WorkflowState:
                    return {"capability": capability}

                def _dispatch_node(state: WorkflowState) -> WorkflowState:
                    s, p = _execute_node(state["capability"])
                    return {"summary": s, "payload": p}

                graph.add_node("classify", _classify_node)
                graph.add_node("dispatch", _dispatch_node)
                graph.set_entry_point("classify")
                graph.add_edge("classify", "dispatch")
                graph.add_edge("dispatch", END)
                compiled = graph.compile()
                final_state = compiled.invoke({"query": req.query})
                summary = final_state["summary"]
                payload = final_state["payload"]
            except ImportError:
                summary, payload = _execute_node(capability)

            trace.append(
                AssistantTraceStep(
                    step=f"route:{capability}",
                    detail=f"Executed {capability} service via {engine_name}.",
                    status="ok",
                )
            )
        except Exception as exc:
            logger.warning("Workflow node '%s' failed: %s", capability, exc)
            detail_msg = getattr(exc, "detail", str(exc))
            trace.append(
                AssistantTraceStep(
                    step=f"route:{capability}",
                    detail=f"Handled failure gracefully: {detail_msg}",
                    status="error",
                )
            )
            return AssistantRouteResponse(
                capability=capability,
                engine=engine_name,
                summary=f"Could not complete the {capability} request: {detail_msg}",
                payload={"error": str(detail_msg)},
                trace=trace,
            )

        # Step 3: Validate result before returning
        is_valid = bool(summary and isinstance(payload, dict))
        trace.append(
            AssistantTraceStep(
                step="validate",
                detail="Verified output structure before responding." if is_valid else "Empty response caught.",
                status="ok" if is_valid else "fallback",
            )
        )

        return AssistantRouteResponse(
            capability=capability,
            engine=engine_name,
            summary=summary,
            payload=payload,
            trace=trace,
        )
