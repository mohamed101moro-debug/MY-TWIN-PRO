"""Sentry must be wired into the active production API entrypoint safely."""

from pathlib import Path

from app.infrastructure.monitoring import sentry_config


def test_sentry_is_optional_without_dsn(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert sentry_config.init_sentry() is False


def test_active_api_entrypoint_initializes_sentry_before_app_creation():
    backend_root = Path(__file__).resolve().parents[1]
    source = (backend_root / "main.py").read_text(encoding="utf-8")
    init_position = source.find("SENTRY_ENABLED = init_sentry()")
    app_position = source.find("app = FastAPI(")
    assert init_position >= 0
    assert app_position > init_position
