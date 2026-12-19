from fastapi.testclient import TestClient
from main import app, config


def test_ready_reports_configured_service(monkeypatch):
    # /ready validates deployment configuration; it must not contact production.
    monkeypatch.setattr(config, "SUPABASE_URL", "https://test-project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SERVICE_KEY", "isolated-test-service-key")
    monkeypatch.setattr(config, "EXPO_PUBLIC_API_URL", "https://api.example.test")

    response = TestClient(app).get("/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["ready"] is True
    assert payload["checks"]["supabase_configured"] is True
    assert payload["checks"]["api_url_configured"] is True
