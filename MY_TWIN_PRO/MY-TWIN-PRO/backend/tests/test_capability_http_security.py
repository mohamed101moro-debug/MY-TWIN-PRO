"""HTTP-level owner-isolation checks for the remaining capability surfaces.

These tests use a synthetic authenticated principal and never call AI providers
or production services. They exercise both the global governance middleware
and the route-level owner-scope dependency.
"""
import pytest
from fastapi.testclient import TestClient

from main import app
from app.api.dependencies.auth import get_current_user_id
from app.core import security
from app.middleware import governance


client = TestClient(app)

POST_CASES = [
    ("/api/business/generate-ideas", {"user_id": "owner-b"}),
    ("/api/code-lab/analyze-idea", {"user_id": "owner-b"}),
    ("/api/dreams/interpret", {"user_id": "owner-b"}),
    ("/api/life-coach/assess-goal", {"user_id": "owner-b"}),
    ("/api/creator/outline", {"user_id": "owner-b"}),
    ("/api/image-lab/analyze", {"user_id": "owner-b"}),
    ("/api/study/start", {"user_id": "owner-b"}),
    ("/api/smart-home/command", {"user_id": "owner-b"}),
]

GET_CASES = [
    "/api/business/dashboard/owner-b",
    "/api/code-lab/dashboard/owner-b",
    "/api/dreams/history/owner-b",
    "/api/life-coach/dashboard/owner-b",
    "/api/creator/dashboard/owner-b",
    "/api/image-lab/dashboard/owner-b",
    "/api/study/dashboard/owner-b",
    "/api/smart-home/environment/owner-b",
]


@pytest.fixture
def authenticated_owner_a(monkeypatch):
    previous = app.dependency_overrides.get(get_current_user_id)
    app.dependency_overrides[get_current_user_id] = lambda: "owner-a"
    monkeypatch.setattr(security, "decode_access_token", lambda _token: {"sub": "owner-a"})
    monkeypatch.setattr(security, "extract_user_id", lambda _payload: "owner-a")

    async def paid_test_tier(_user_id, _payload=None):
        return "yearly"

    monkeypatch.setattr(governance, "_live_tier", paid_test_tier)
    try:
        yield {"Authorization": "Bearer synthetic-valid-test-token"}
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_current_user_id, None)
        else:
            app.dependency_overrides[get_current_user_id] = previous


@pytest.mark.parametrize(("path", "payload"), POST_CASES)
def test_capability_post_rejects_spoofed_body_owner(authenticated_owner_a, path, payload):
    response = client.post(path, json=payload, headers=authenticated_owner_a)
    assert response.status_code == 403, (path, response.status_code, response.text)
    payload = response.json()
    # Governed routers reject at middleware; creator uses the route-level scope guard.
    assert (
        payload.get("error", {}).get("code") == "IDENTITY_MISMATCH"
        or payload.get("detail") == "user_scope_mismatch"
    )


@pytest.mark.parametrize("path", GET_CASES)
def test_capability_get_rejects_spoofed_path_owner(authenticated_owner_a, path):
    response = client.get(path, headers=authenticated_owner_a)
    assert response.status_code == 403, (path, response.status_code, response.text)
    assert response.json()["detail"] == "user_scope_mismatch"


def test_task_manager_http_routes_require_verified_authentication():
    response = client.get("/api/pass/tasks")
    assert response.status_code == 401
