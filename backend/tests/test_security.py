"""Security & multi-tenant authorization isolation tests (IDOR checks)."""

from __future__ import annotations

from conftest import make_pdf_bytes, register_and_login


def test_cross_user_isolation_across_all_resources(test_env):
    client = test_env["client"]
    alice = register_and_login(client, "Alice", "sec_alice@test.com")
    bob = register_and_login(client, "Bob", "sec_bob@test.com")

    # Alice uploads a private PDF
    alice_pdf = make_pdf_bytes(
        ["Project Helios secret launch protocol specifies rotating quantum encryption keys every hour."]
    )
    doc = client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("alice_private.pdf", alice_pdf, "application/pdf")},
    ).json()

    # Alice creates a chat conversation, quiz, attempt, and study plan
    chat = client.post(
        "/api/chat",
        headers=alice["headers"],
        json={"message": "What does Project Helios specify about encryption keys?"},
    ).json()
    quiz = client.post(
        "/api/quizzes/generate",
        headers=alice["headers"],
        json={"document_id": doc["id"], "question_count": 2},
    ).json()
    attempt = client.post(
        f"/api/quizzes/{quiz['id']}/submit",
        headers=alice["headers"],
        json={"answers": {}},
    ).json()
    plan = client.post(
        "/api/study-plans",
        headers=alice["headers"],
        json={"title": "Alice Private Plan", "topics": [{"topic": "Crypto", "importance": "high"}]},
    ).json()

    # Bob CANNOT retrieve Alice's document chunks via RAG chat
    bob_chat = client.post(
        "/api/chat",
        headers=bob["headers"],
        json={"message": "What does Project Helios specify about rotating quantum encryption keys?"},
    ).json()
    assert bob_chat["insufficient_context"] is True
    assert bob_chat["citations"] == []

    # Bob CANNOT pass Alice's document_id explicitly
    bob_scoped = client.post(
        "/api/chat",
        headers=bob["headers"],
        json={"message": "Project Helios keys", "document_ids": [doc["id"]]},
    )
    assert bob_scoped.status_code == 404

    # Bob gets 404 on every private resource owned by Alice
    checks = [
        ("GET", f"/api/documents/{doc['id']}"),
        ("GET", f"/api/documents/{doc['id']}/chunks"),
        ("DELETE", f"/api/documents/{doc['id']}"),
        ("GET", f"/api/conversations/{chat['conversation_id']}"),
        ("DELETE", f"/api/conversations/{chat['conversation_id']}"),
        ("GET", f"/api/quizzes/{quiz['id']}"),
        ("POST", f"/api/quizzes/{quiz['id']}/submit"),
        ("DELETE", f"/api/quizzes/{quiz['id']}"),
        ("GET", f"/api/quizzes/attempts/{attempt['id']}"),
        ("GET", f"/api/study-plans/{plan['id']}"),
        ("DELETE", f"/api/study-plans/{plan['id']}"),
    ]
    for method, path in checks:
        kwargs = {"json": {"answers": {}}} if method == "POST" else {}
        resp = client.request(method, path, headers=bob["headers"], **kwargs)
        assert resp.status_code == 404, f"Bob should not access {method} {path} (got {resp.status_code})"

    # Bob's list endpoints are completely empty
    assert client.get("/api/documents", headers=bob["headers"]).json()["total"] == 0
    assert client.get("/api/quizzes", headers=bob["headers"]).json() == []
    assert client.get("/api/study-plans", headers=bob["headers"]).json() == []
