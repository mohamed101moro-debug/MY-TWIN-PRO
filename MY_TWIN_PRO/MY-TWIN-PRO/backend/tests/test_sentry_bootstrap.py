"""Sentry must initialize safely in the active production API entrypoint."""

from pathlib import Path

from app.infrastructure.monitoring import sentry_config


def test_sentry_is_optional_without_dsn(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert sentry_config.init_sentry() is False


def test_sentry_uses_stable_sdk_options(monkeypatch):
    calls = {}
    monkeypatch.setenv("SENTRY_DSN", "https://public@example.invalid/1")
    monkeypatch.setenv("ENVIRONMENT", "production")

    def fake_init(**kwargs):
        calls.update(kwargs)

    monkeypatch.setattr(sentry_config.sentry_sdk, "init", fake_init)
    monkeypatch.setattr(sentry_config.sentry_sdk, "set_tag", lambda *_args: None)

    assert sentry_config.init_sentry() is True
    assert calls["environment"] == "production"
    assert calls["traces_sample_rate"] == 0.3
    assert calls["max_breadcrumbs"] == 100
    assert calls["attach_stacktrace"] is True
    assert "integrations" not in calls
    assert "send_default_pii" not in calls


def test_sentry_initialization_failure_does_not_crash_api(monkeypatch):
    monkeypatch.setenv("SENTRY_DSN", "https://public@example.invalid/1")

    def fail_init(**_kwargs):
        raise TypeError("incompatible SDK signature")

    monkeypatch.setattr(sentry_config.sentry_sdk, "init", fail_init)
    assert sentry_config.init_sentry() is False


def test_active_api_entrypoint_initializes_sentry_before_app_creation():
    backend_root = Path(__file__).resolve().parents[1]
    source = (backend_root / "main.py").read_text(encoding="utf-8")
    init_position = source.find("SENTRY_ENABLED = init_sentry()")
    app_position = source.find("app = FastAPI(")
    assert init_position >= 0
    assert app_position > init_position
