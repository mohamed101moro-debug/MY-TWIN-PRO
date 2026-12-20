"""Current public API contract tests (no production credentials or AI calls)."""
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_root_reports_current_living_runtime_contract():
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "My Twin"
    assert payload["status"] == "alive"
    assert "kernel" in payload
    assert isinstance(payload["engines"], int)


def test_health_reports_current_api_contract():
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["api"] == "healthy"
    assert payload["version"] == "23.0.0"
    assert "kernel" not in payload
    assert "disabled" not in payload


def test_compatibility_health_endpoint_is_live():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "status": "healthy",
        "service": "my-twin-pro",
    }


def test_chat_requires_a_verified_user():
    response = client.post("/api/chat", json={"message": "مرحباً", "lang": "ar"})
    assert response.status_code == 401


def test_profile_and_memory_routes_require_a_verified_user():
    profile = client.get("/api/profile/")
    memories = client.get("/api/memories/")
    assert profile.status_code == 401
    assert memories.status_code == 401
