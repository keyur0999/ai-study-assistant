"""Tests for PDF upload validation, extraction, cleaning, chunking, duplicates, and deletion."""

from __future__ import annotations

from pathlib import Path

from conftest import make_blank_pdf_bytes, make_pdf_bytes, register_and_login


def test_upload_valid_multipage_pdf_and_delete(test_env):
    client = test_env["client"]
    vector_store = test_env["vector_store"]
    alice = register_and_login(client, "Alice", "alice@test.com")

    pdf_bytes = make_pdf_bytes(
        [
            "Neural networks consist of interconnected layers of artificial neurons. "
            "Each neuron computes a weighted sum of inputs followed by a nonlinear activation function.",
            "Backpropagation calculates gradients of the loss function with respect to each weight "
            "using the chain rule of calculus so gradient descent can optimize parameters.",
            "Regularization techniques such as dropout and weight decay prevent overfitting by "
            "constraining model complexity during training.",
        ],
        header="CS101 Lecture Notes",
        footer="Confidential Draft",
    )

    resp = client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("neural_notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    doc = resp.json()
    assert doc["status"] == "completed"
    assert doc["page_count"] == 3
    assert doc["chunk_count"] >= 3

    # Verify repeated header/footer were stripped from chunks
    chunks_resp = client.get(f"/api/documents/{doc['id']}/chunks", headers=alice["headers"])
    assert chunks_resp.status_code == 200
    chunks = chunks_resp.json()
    assert len(chunks) == doc["chunk_count"]
    assert all("CS101 Lecture Notes" not in c["text"] for c in chunks)
    assert {c["page_number"] for c in chunks} == {1, 2, 3}

    # Duplicate upload rejected with 409
    dup_resp = client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("neural_notes_copy.pdf", pdf_bytes, "application/pdf")},
    )
    assert dup_resp.status_code == 409

    # Delete removes DB record, file, and vector entries
    del_resp = client.delete(f"/api/documents/{doc['id']}", headers=alice["headers"])
    assert del_resp.status_code == 200
    get_after = client.get(f"/api/documents/{doc['id']}", headers=alice["headers"])
    assert get_after.status_code == 404
    assert len(vector_store._records) == 0


def test_upload_rejects_invalid_types_sizes_and_headers(test_env):
    client = test_env["client"]
    alice = register_and_login(client, "Alice", "alice2@test.com")

    # Unsupported extension / type
    txt_resp = client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert txt_resp.status_code == 400

    # Fake PDF bytes
    fake_pdf = client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("fake.pdf", b"NOT_A_REAL_PDF_FILE", "application/pdf")},
    )
    assert fake_pdf.status_code == 400

    # Oversized (> 1 MB test limit)
    huge_pdf = b"%PDF-1.4\n" + (b"A" * (1024 * 1024 + 100))
    big_resp = client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("huge.pdf", huge_pdf, "application/pdf")},
    )
    assert big_resp.status_code == 413


def test_empty_and_corrupted_pdfs_fail_gracefully(test_env):
    client = test_env["client"]
    alice = register_and_login(client, "Alice", "alice3@test.com")

    # Blank PDF (no selectable text)
    blank = make_blank_pdf_bytes()
    resp_blank = client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("blank_scan.pdf", blank, "application/pdf")},
    )
    assert resp_blank.status_code == 201
    assert resp_blank.json()["status"] == "failed"
    assert resp_blank.json()["error_message"]

    # Corrupted PDF with valid magic header
    corrupt = client.post(
        "/api/documents/upload",
        headers=alice["headers"],
        files={"file": ("corrupt.pdf", b"%PDF-1.7\ngarbage-corrupted-bytes", "application/pdf")},
    )
    assert corrupt.status_code == 201
    assert corrupt.json()["status"] == "failed"
    assert corrupt.json()["error_message"]
