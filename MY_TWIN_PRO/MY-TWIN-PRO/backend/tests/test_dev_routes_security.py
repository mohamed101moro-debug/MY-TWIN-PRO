import pytest
from fastapi import HTTPException

from app.api.routes import dev


def test_dev_routes_are_disabled_by_default_and_in_production(monkeypatch):
    monkeypatch.setattr(dev, "DEV_ROUTES_ENABLED", True)
    monkeypatch.setattr(dev, "APP_ENV", "production")
    monkeypatch.setattr(dev, "DEV_SECRET", "test-secret")
    with pytest.raises(HTTPException) as exc:
        dev.require_dev_access("test-secret")
    assert exc.value.status_code == 404


def test_dev_routes_require_explicit_enablement_and_secret(monkeypatch):
    monkeypatch.setattr(dev, "APP_ENV", "development")
    monkeypatch.setattr(dev, "DEV_SECRET", "test-secret")

    monkeypatch.setattr(dev, "DEV_ROUTES_ENABLED", False)
    with pytest.raises(HTTPException) as disabled:
        dev.require_dev_access("test-secret")
    assert disabled.value.status_code == 404

    monkeypatch.setattr(dev, "DEV_ROUTES_ENABLED", True)
    monkeypatch.setattr(dev, "DEV_SECRET", "")
    with pytest.raises(HTTPException) as no_secret:
        dev.require_dev_access("test-secret")
    assert no_secret.value.status_code == 404


def test_dev_routes_require_constant_time_header_secret_match(monkeypatch):
    monkeypatch.setattr(dev, "APP_ENV", "test")
    monkeypatch.setattr(dev, "DEV_ROUTES_ENABLED", True)
    monkeypatch.setattr(dev, "DEV_SECRET", "test-secret")

    with pytest.raises(HTTPException) as wrong:
        dev.require_dev_access("wrong")
    assert wrong.value.status_code == 403

    assert dev.require_dev_access("test-secret") is None
