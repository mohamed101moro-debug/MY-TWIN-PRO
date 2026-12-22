from app.core import observability


def test_telemetry_is_optional_when_railway_exporter_is_absent(monkeypatch):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", raising=False)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    assert observability.configure_telemetry(object()) is False



def test_railway_service_name_is_used_when_otel_name_is_unset(monkeypatch):
    monkeypatch.delenv("OTEL_SERVICE_NAME", raising=False)
    monkeypatch.setenv("RAILWAY_SERVICE_NAME", "MY-TWIN-PRO")
    assert observability._service_name() == "MY-TWIN-PRO"


def test_explicit_otel_service_name_takes_precedence(monkeypatch):
    monkeypatch.setenv("RAILWAY_SERVICE_NAME", "MY-TWIN-PRO")
    monkeypatch.setenv("OTEL_SERVICE_NAME", "mytwin-custom")
    assert observability._service_name() == "mytwin-custom"


def test_fastapi_telemetry_is_initialized_after_route_registration():
    from pathlib import Path

    backend_root = Path(__file__).resolve().parents[1]
    source = (backend_root / "main.py").read_text(encoding="utf-8")
    telemetry_position = source.rfind("configure_telemetry(app)")
    assert telemetry_position > source.rfind("app.include_router(api_router)")
    assert telemetry_position > source.rfind('@app.get("/health")')
    assert telemetry_position > source.rfind('@app.middleware("http")')
