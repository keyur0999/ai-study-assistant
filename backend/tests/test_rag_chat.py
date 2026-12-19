"""Tests for RAG retrieval grounding, real page citations, scoping, and honest refusal."""

from __future__ import annotations

from conftest import make_pdf_bytes, register_and_login


def test_rag_chat_cites_real_page_and_refuses_offtopic(test_env):
    client = test_env["client"]
    alice = register_and_login(client, "Alice", "rag_alice@test.com")

    # Question before uploading any PDF
    empty_chat = client.post(
        "/api/chat",
        headers=alice["headers"],
        json={"message": "What is photosynthesis?"},
    )
    assert empty_chat.status_code == 200
    assert empty_chat.json()["insufficient_context"] is True
    assert empty_chat.json()["citations"] == []

    # Upload a 2-page PDF with distinct topics on each page
    pdf_bytes = make_pdf_bytes(
        [
            "Photosynthesis is the biochemical process used by plants and algae to convert "
            "light energy into chemical energy stored in glucose molecules inside chloroplasts.",
            "Mitochondria generate adenosine triphosphate through cellular respiration, "
            "breaking down glucose using oxygen in the citric acid cycle and electron transport chain.",
        ]
    )
    up = client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("biology_guide.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    # Ask about page 2 topic -> must cite page 2 accurately
    ans = client.post(
        "/api/chat",
        headers=alice["headers"],
        json={
            "message": "How do mitochondria generate adenosine triphosphate through cellular respiration?",
            "document_ids": [doc_id],
        },
    )
    assert ans.status_code == 200
    data = ans.json()
    assert data["insufficient_context"] is False
    assert len(data["citations"]) >= 1
    assert data["citations"][0]["document_id"] == doc_id
    assert data["citations"][0]["page_number"] == 2
    assert data["citations"][0]["document_title"] == "biology_guide.pdf"

    # Follow-up off-topic question -> must admit insufficient information
    off = client.post(
        "/api/chat",
        headers=alice["headers"],
        json={
            "message": "Who won the FIFA World Cup final in 1998 and what was the stadium name?",
            "document_ids": [doc_id],
            "conversation_id": data["conversation_id"],
        },
    )
    assert off.status_code == 200
    off_data = off.json()
    assert off_data["insufficient_context"] is True
    assert off_data["citations"] == []

    # Conversation history persisted with 4 messages (2 user + 2 assistant)
    conv = client.get(
        f"/api/conversations/{data['conversation_id']}",
        headers=alice["headers"],
    )
    assert conv.status_code == 200
    assert len(conv.json()["messages"]) == 4


def test_rag_chat_respects_document_scope(test_env):
    client = test_env["client"]
    alice = register_and_login(client, "Alice", "scope_alice@test.com")

    doc_a_pdf = make_pdf_bytes(
        ["HTTP uses stateless request response messages over TCP sockets and supports GET POST PUT DELETE methods."]
    )
    doc_b_pdf = make_pdf_bytes(
        ["Binary search divides a sorted array in half at every step achieving logarithmic time complexity."]
    )
    doc_a = client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("networking.pdf", doc_a_pdf, "application/pdf")},
    ).json()
    client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("algorithms.pdf", doc_b_pdf, "application/pdf")},
    )

    # Scoped strictly to networking.pdf, asking about binary search should NOT pull algorithms.pdf
    scoped = client.post(
        "/api/chat",
        headers=alice["headers"],
        json={
            "message": "How does binary search divide a sorted array for logarithmic complexity?",
            "document_ids": [doc_a["id"]],
        },
    )
    assert scoped.status_code == 200
    assert scoped.json()["insufficient_context"] is True
    assert scoped.json()["citations"] == []


def test_overview_summary_page_queries_and_short_keyword_qa(test_env):
    client = test_env["client"]
    alice = register_and_login(client, "Alice", "overview_alice@test.com")

    cheatsheet = make_pdf_bytes(
        [
            "Python Basics\nShowing Output\nThe print function displays output.\nprint('hello')\nTaking Input\nvar = input('name: ')",
            "Loops and Range\nrange(start, stop, step) generates sequences.\nfor i in range(5):\n    print(i)",
            "Object Oriented Programming\nOOP supports inheritance, polymorphism, encapsulation, and abstraction.\nclass Person:\n    pass",
        ]
    )
    up = client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("python_sheet.pdf", cheatsheet, "application/pdf")},
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    # Broad summary / typo queries must cover ALL pages instead of refusing
    for prompt in ["sumriz pdf", "explain pdf", "explain topics from pdf"]:
        res = client.post(
            "/api/chat",
            headers=alice["headers"],
            json={"message": prompt, "document_ids": [doc_id]},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["insufficient_context"] is False, f"Failed for prompt: {prompt}"
        cited_pages = {c["page_number"] for c in body["citations"]}
        assert cited_pages == {1, 2, 3}, f"Expected all 3 pages cited for {prompt}, got {cited_pages}"

    # Explicit page-number word query must return exact requested page
    p1 = client.post(
        "/api/chat",
        headers=alice["headers"],
        json={"message": "explain page one", "document_ids": [doc_id]},
    ).json()
    assert p1["insufficient_context"] is False
    assert [c["page_number"] for c in p1["citations"]] == [1]
    assert "print" in p1["answer"].lower()

    # Out-of-range page handled gracefully
    p9 = client.post(
        "/api/chat",
        headers=alice["headers"],
        json={"message": "explain page 99", "document_ids": [doc_id]},
    ).json()
    assert p9["insufficient_context"] is True

    # Short technical keyword query hits page 3 cleanly
    oop = client.post(
        "/api/chat",
        headers=alice["headers"],
        json={"message": "explain OOP", "document_ids": [doc_id]},
    ).json()
    assert oop["insufficient_context"] is False
    assert oop["citations"][0]["page_number"] == 3
    assert "inheritance" in oop["answer"].lower()

    # Reprocess endpoint refreshes document cleanly
    reproc = client.post(f"/api/documents/{doc_id}/reprocess", headers=alice["headers"])
    assert reproc.status_code == 200
    assert reproc.json()["status"] == "completed"
    assert reproc.json()["chunk_count"] >= 3
