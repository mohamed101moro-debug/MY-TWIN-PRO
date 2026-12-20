from types import SimpleNamespace

from fastapi.testclient import TestClient
from main import app, config
from app.infrastructure.database import supabase_client
from app.core.capability_lifecycle import REQUIRED_CAPABILITIES


class FakeQuery:
    def select(self, *_args):
        return self

    def limit(self, *_args):
        return self

    def execute(self):
        return SimpleNamespace(data=[])


class FakeDatabase:
    def table(self, name):
        assert name == "profiles"
        return FakeQuery()


def _configure(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "https://test-project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SERVICE_KEY", "isolated-test-service-key")
    monkeypatch.setattr(config, "EXPO_PUBLIC_API_URL", "https://api.example.test")
    monkeypatch.setattr(
        app.state,
        "capability_status",
        {name: {"ready": True, "state": "ready"} for name in REQUIRED_CAPABILITIES},
        raising=False,
    )


def test_ready_requires_a_successful_supabase_round_trip(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setattr(supabase_client, "get_db", lambda: FakeDatabase())

    response = TestClient(app).get("/ready")

    assert response.status_code == 200
    payload = response.json()
    assert payload["ready"] is True
    assert payload["checks"]["supabase_configured"] is True
    assert payload["checks"]["api_url_configured"] is True
    assert payload["checks"]["supabase_reachable"] is True
    assert payload["checks"]["capabilities_initialized"] is True
    assert payload["checks"]["capability_routes_registered"] is True
    assert payload["route_registry"]["registered"] == 9


def test_ready_fails_closed_when_supabase_is_unreachable(monkeypatch):
    _configure(monkeypatch)

    def unavailable():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(supabase_client, "get_db", unavailable)
    response = TestClient(app).get("/ready")

    assert response.status_code == 503
    payload = response.json()
    assert payload["ready"] is False
    assert payload["checks"]["supabase_reachable"] is False
