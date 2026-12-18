"""Tests for authentication, JWT protection, and health endpoint."""

from __future__ import annotations

from conftest import register_and_login


def test_health_endpoint_exposes_privacy_disclosure(test_env):
    client = test_env["client"]
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "online"
    assert data["database"]["ok"] is True
    assert "privacy" in data
    assert "external_data_processor" in data["privacy"]


def test_register_login_and_me_flow(test_env):
    client = test_env["client"]

    # Register
    user = register_and_login(client, "Alice Learner", "ALICE@Example.com", "AlicePass123!")
    assert user["user"]["email"] == "alice@example.com"

    # Duplicate registration rejected
    dup = client.post(
        "/api/auth/register",
        json={"name": "Alice Two", "email": "alice@example.com", "password": "OtherPassword1!"},
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # Valid JSON login
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "AlicePass123!"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    # OAuth2 form token login
    form_resp = client.post(
        "/api/auth/token",
        data={"username": "alice@example.com", "password": "AlicePass123!"},
    )
    assert form_resp.status_code == 200

    # /me with valid token
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["name"] == "Alice Learner"


def test_protected_routes_require_valid_jwt(test_env):
    client = test_env["client"]
    protected = [
        ("GET", "/api/auth/me"),
        ("GET", "/api/documents"),
        ("POST", "/api/chat"),
        ("GET", "/api/conversations"),
        ("GET", "/api/quizzes"),
        ("GET", "/api/progress/summary"),
        ("GET", "/api/study-plans"),
    ]
    for method, path in protected:
        resp = client.request(method, path)
        assert resp.status_code == 401, f"{method} {path} should require auth"

    bad = client.get("/api/documents", headers={"Authorization": "Bearer not-a-real-token"})
    assert bad.status_code == 401
