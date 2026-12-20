import pytest
from fastapi import HTTPException

from main import app
from app.api.routes import admin
from app.api.dependencies.auth import get_current_user_id


def _route(path):
    return next(route for route in app.routes if getattr(route, "path", None) == path)


def test_admin_kernel_route_requires_admin_key_dependency():
    route = _route("/admin/kernel")
    assert any(dependency.call is admin.verify_admin for dependency in route.dependant.dependencies)


def test_system_status_requires_authenticated_user():
    route = _route("/api/system/status")
    assert any(dependency.call is get_current_user_id for dependency in route.dependant.dependencies)


@pytest.mark.asyncio
async def test_admin_verifier_rejects_invalid_key_and_accepts_configured_key(monkeypatch):
    monkeypatch.setattr(admin, "ADMIN_KEY", "test-admin-key")

    with pytest.raises(HTTPException) as error:
        await admin.verify_admin(x_admin_key="wrong-key")
    assert error.value.status_code == 403

    assert await admin.verify_admin(x_admin_key="test-admin-key") is None
