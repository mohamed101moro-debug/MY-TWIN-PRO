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
