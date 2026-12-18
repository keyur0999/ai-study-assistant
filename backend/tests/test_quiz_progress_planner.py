"""Tests for quiz generation validation, grading, weak-topic analytics, planner, and workflow."""

from __future__ import annotations

from datetime import date, timedelta

from conftest import make_pdf_bytes, register_and_login


def _upload_sample_doc(client, headers) -> str:
    pdf_bytes = make_pdf_bytes(
        [
            "Operating systems manage hardware resources and provide scheduling, memory virtualization, and file systems. "
            "Virtual memory maps virtual addresses to physical frames using page tables and a translation lookaside buffer.",
            "Deadlocks occur when four Coffman conditions hold simultaneously: mutual exclusion, hold and wait, "
            "no preemption, and circular wait among competing processes.",
            "Concurrency bugs such as race conditions arise when multiple threads mutate shared state without proper "
            "synchronization primitives like mutexes, semaphores, or condition variables.",
        ]
    )
    resp = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("os_notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_quiz_generation_hides_answers_and_scores_attempts(test_env):
    client = test_env["client"]
    alice = register_and_login(client, "Alice", "quiz_alice@test.com")
    doc_id = _upload_sample_doc(client, alice["headers"])

    gen = client.post(
        "/api/quizzes/generate",
        headers=alice["headers"],
        json={
            "document_id": doc_id,
            "question_count": 4,
            "difficulty": "medium",
            "include_short_answer": True,
        },
    )
    assert gen.status_code == 201, gen.text
    quiz = gen.json()
    assert quiz["question_count"] == 4
    # Correct answers must NOT leak when fetching an active quiz
    for q in quiz["questions"]:
        assert "answer" not in q
        assert q["source_page"] in {1, 2, 3}

    # Verify /quizzes/attempts static route doesn't collide with /{quiz_id}
    empty_attempts = client.get("/api/quizzes/attempts", headers=alice["headers"])
    assert empty_attempts.status_code == 200
    assert empty_attempts.json() == []

    # Build answers (intentionally leave MCQs blank/wrong and submit partial short answer)
    answers = {}
    for q in quiz["questions"]:
        if q["question_type"] == "mcq":
            answers[q["id"]] = q["options"][0]
        else:
            answers[q["id"]] = "Deadlocks and virtual memory manage processes and page tables."

    submit = client.post(
        f"/api/quizzes/{quiz['id']}/submit",
        headers=alice["headers"],
        json={"answers": answers},
    )
    assert submit.status_code == 200, submit.text
    attempt = submit.json()
    assert attempt["total_questions"] == 4
    assert 0.0 <= attempt["score"] <= 100.0
    assert len(attempt["results"]) == 4

    # Attempt summary & detail endpoints work
    attempts_list = client.get("/api/quizzes/attempts", headers=alice["headers"])
    assert attempts_list.status_code == 200
    assert len(attempts_list.json()) == 1

    detail = client.get(f"/api/quizzes/attempts/{attempt['id']}", headers=alice["headers"])
    assert detail.status_code == 200
    assert detail.json()["id"] == attempt["id"]


def test_invalid_llm_quiz_json_is_rejected_and_safely_falls_back(test_env):
    client = test_env["client"]
    quiz_service = test_env["quiz_service"]
    alice = register_and_login(client, "Alice", "retry_alice@test.com")
    doc_id = _upload_sample_doc(client, alice["headers"])

    # Simulate an LLM returning malformed JSON schema twice
    calls = {"count": 0}
    orig = quiz_service.llm_service.generate_quiz_raw

    def _broken_llm(**kwargs):
        calls["count"] += 1
        return {"questions": [{"question_type": "mcq", "prompt": "Too short", "options": ["only one"], "answer": "missing"}]}, "mock-llm"

    quiz_service.llm_service.generate_quiz_raw = _broken_llm
    try:
        gen = client.post(
            "/api/quizzes/generate",
            headers=alice["headers"],
            json={"document_id": doc_id, "question_count": 2, "difficulty": "easy"},
        )
    finally:
        quiz_service.llm_service.generate_quiz_raw = orig

    assert gen.status_code == 201
    assert calls["count"] == 2  # initial attempt + validation retry
    assert gen.json()["provider_used"] == "local-fallback"
    assert gen.json()["question_count"] == 2


def test_weak_topic_rule_requires_minimum_attempts_and_feeds_planner(test_env):
    client = test_env["client"]
    session_factory = test_env["session_factory"]
    alice = register_and_login(client, "Alice", "prog_alice@test.com")

    # Seed 1 quiz with 2 questions on "Graphs" (insufficient data) and 3 on "Dynamic Programming" (weak)
    from app.db.models import AnswerSubmission, Question, Quiz, QuizAttempt

    db = session_factory()
    quiz = Quiz(
        user_id=alice["user"]["id"],
        title="Algorithms Diagnostic",
        difficulty="medium",
        question_count=5,
    )
    db.add(quiz)
    db.flush()

    q_list = [
        Question(quiz_id=quiz.id, question_type="mcq", topic="Graphs", prompt="BFS uses?", options_json='["Queue","Stack","Heap"]', answer="Queue", explanation="FIFO", order_index=0),
        Question(quiz_id=quiz.id, question_type="mcq", topic="Graphs", prompt="DFS uses?", options_json='["Stack","Queue","Heap"]', answer="Stack", explanation="LIFO", order_index=1),
        Question(quiz_id=quiz.id, question_type="mcq", topic="Dynamic Programming", prompt="Memoization?", options_json='["Cache","Sort","Hash"]', answer="Cache", explanation="Top-down cache", order_index=2),
        Question(quiz_id=quiz.id, question_type="mcq", topic="Dynamic Programming", prompt="Optimal substructure?", options_json='["Yes","No","Maybe"]', answer="Yes", explanation="Required", order_index=3),
        Question(quiz_id=quiz.id, question_type="mcq", topic="Dynamic Programming", prompt="Overlapping subproblems?", options_json='["Yes","No","Maybe"]', answer="Yes", explanation="Required", order_index=4),
    ]
    db.add_all(q_list)
    db.flush()

    attempt = QuizAttempt(
        user_id=alice["user"]["id"],
        quiz_id=quiz.id,
        score=20.0,
        correct_count=1,
        total_questions=5,
    )
    db.add(attempt)
    db.flush()

    # Graphs: 0/2 (must NOT be flagged weak because min_attempts=3)
    # Dynamic Programming: 1/3 (33.3% -> MUST be flagged weak)
    db.add_all(
        [
            AnswerSubmission(attempt_id=attempt.id, question_id=q_list[0].id, submitted_answer="Stack", awarded_score=0.0, is_correct=False),
            AnswerSubmission(attempt_id=attempt.id, question_id=q_list[1].id, submitted_answer="Queue", awarded_score=0.0, is_correct=False),
            AnswerSubmission(attempt_id=attempt.id, question_id=q_list[2].id, submitted_answer="Cache", awarded_score=1.0, is_correct=True),
            AnswerSubmission(attempt_id=attempt.id, question_id=q_list[3].id, submitted_answer="No", awarded_score=0.0, is_correct=False),
            AnswerSubmission(attempt_id=attempt.id, question_id=q_list[4].id, submitted_answer="No", awarded_score=0.0, is_correct=False),
        ]
    )
    db.commit()
    db.close()

    prog = client.get("/api/progress/summary", headers=alice["headers"])
    assert prog.status_code == 200
    summary = prog.json()
    by_topic = {t["topic"]: t for t in summary["topics"]}
    assert by_topic["Graphs"]["is_weak"] is False
    assert by_topic["Graphs"]["status_label"] == "insufficient_data"
    assert by_topic["Dynamic Programming"]["is_weak"] is True
    assert by_topic["Dynamic Programming"]["status_label"] == "needs_revision"
    assert "1/3" in by_topic["Dynamic Programming"]["evidence"]

    # Create study plan automatically incorporating weak topic + custom deadline
    deadline = (date.today() + timedelta(days=4)).isoformat()
    plan_resp = client.post(
        "/api/study-plans",
        headers=alice["headers"],
        json={
            "title": "Midterm Revision",
            "daily_minutes": 60,
            "include_weak_topics": True,
            "topics": [{"topic": "Operating Systems", "deadline": deadline, "importance": "high"}],
        },
    )
    assert plan_resp.status_code == 201, plan_resp.text
    plan = plan_resp.json()
    task_topics = {t["topic"] for t in plan["tasks"]}
    assert "Dynamic Programming" in task_topics
    assert "Operating Systems" in task_topics

    # Mark all tasks completed -> plan status becomes completed
    for task in plan["tasks"]:
        patch = client.patch(
            f"/api/study-plans/{plan['id']}/tasks/{task['id']}",
            headers=alice["headers"],
            json={"status": "completed"},
        )
        assert patch.status_code == 200
    refreshed = client.get(f"/api/study-plans/{plan['id']}", headers=alice["headers"]).json()
    assert refreshed["status"] == "completed"


def test_workflow_router_dispatches_capabilities(test_env):
    client = test_env["client"]
    alice = register_and_login(client, "Alice", "wf_alice@test.com")
    _upload_sample_doc(client, alice["headers"])

    p_resp = client.post(
        "/api/assistant/route",
        headers=alice["headers"],
        json={"query": "Show my progress and weak topics"},
    )
    assert p_resp.status_code == 200
    assert p_resp.json()["capability"] == "progress"
    assert len(p_resp.json()["trace"]) == 3

    q_resp = client.post(
        "/api/assistant/route",
        headers=alice["headers"],
        json={"query": "Quiz me on deadlocks and Coffman conditions", "question_count": 2},
    )
    assert q_resp.status_code == 200
    assert q_resp.json()["capability"] == "quiz"
    assert q_resp.json()["payload"]["question_count"] == 2

    plan_resp = client.post(
        "/api/assistant/route",
        headers=alice["headers"],
        json={"query": "Build me a study plan for this week", "daily_minutes": 45},
    )
    assert plan_resp.status_code == 200
    assert plan_resp.json()["capability"] == "planner"

    tutor_resp = client.post(
        "/api/assistant/route",
        headers=alice["headers"],
        json={"query": "Explain virtual memory and page tables"},
    )
    assert tutor_resp.status_code == 200
    assert tutor_resp.json()["capability"] == "tutor"
