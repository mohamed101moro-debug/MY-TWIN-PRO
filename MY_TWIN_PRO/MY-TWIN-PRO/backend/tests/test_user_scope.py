"""Security regression tests for request identity, billing, and privileged routes."""
import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.api.dependencies.user_scope import enforce_user_scope


def make_request(method="GET", query=b"", path_params=None, body=b"", content_type=b"application/json"):
    scope = {
        "type": "http",
        "method": method,
        "path": "/api/test",
        "query_string": query,
        "headers": [(b"content-type", content_type)] if body else [],
        "path_params": path_params or {},
        "server": ("testserver", 80),
        "client": ("testclient", 1234),
        "scheme": "http",
        "root_path": "",
    }
    sent = False
    async def receive():
        nonlocal sent
        if sent:
            return {"type": "http.request", "body": b"", "more_body": False}
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}
    return Request(scope, receive)


@pytest.mark.asyncio
async def test_user_scope_accepts_only_authenticated_query_owner():
    request = make_request(query=b"user_id=user-a")
    assert await enforce_user_scope(request, "user-a") == "user-a"
    with pytest.raises(HTTPException) as error:
        await enforce_user_scope(make_request(query=b"user_id=user-b"), "user-a")
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_user_scope_rejects_path_and_nested_body_spoofing():
    with pytest.raises(HTTPException) as path_error:
        await enforce_user_scope(
            make_request(path_params={"user_id": "user-b"}), "user-a"
        )
    assert path_error.value.status_code == 403

    body = b'{"profile":{"user_id":"user-b"},"payload":{"message":"test"}}'
    with pytest.raises(HTTPException) as body_error:
        await enforce_user_scope(make_request(method="POST", body=body), "user-a")
    assert body_error.value.status_code == 403


@pytest.mark.asyncio
async def test_user_scope_allows_body_without_client_identity():
    body = b'{"prompt":"describe this image"}'
    request = make_request(method="POST", body=body)
    assert await enforce_user_scope(request, "authenticated-user") == "authenticated-user"


@pytest.mark.asyncio
async def test_legacy_purchase_routes_delegate_to_canonical_server_verifier(monkeypatch):
    from app.api.routes import billing, billing_routes, economy_routes

    calls = []
    async def canonical(request, user_id):
        calls.append((request.product_id, request.purchase_token, user_id))
        return {"verified": True, "tier": "plus"}

    monkeypatch.setattr(billing, "verify_purchase", canonical)
    payload = {"sku": "mytwin_plus_monthly", "token": "verified-token", "tier": "yearly"}
    await billing_routes.purchase_verify(payload, uid="user-a")
    await economy_routes.purchase_record(payload, uid="user-a")
    assert calls == [
        ("mytwin_plus_monthly", "verified-token", "user-a"),
        ("mytwin_plus_monthly", "verified-token", "user-a"),
    ]


@pytest.mark.asyncio
async def test_unauthenticated_rtdn_is_disabled():
    from app.api.routes.billing_routes import rtdn
    with pytest.raises(HTTPException) as error:
        await rtdn(None)
    assert error.value.status_code == 503


def test_dev_routes_are_disabled_in_production(monkeypatch):
    from app.api.routes import dev
    monkeypatch.setattr(dev, "APP_ENV", "production")
    monkeypatch.setattr(dev, "DEV_SECRET", "configured-secret")
    with pytest.raises(HTTPException) as error:
        dev.require_dev_access("configured-secret")
    assert error.value.status_code == 404


def test_admin_route_fails_closed_when_secret_is_missing(monkeypatch):
    from app.api.routes import admin_routes
    monkeypatch.setattr(admin_routes, "ADMIN_SECRET", "")
    with pytest.raises(HTTPException) as error:
        admin_routes.verify_admin("")
    assert error.value.status_code == 403


def test_image_lab_has_no_shared_test_user_default():
    from app.api.routes.image_lab_routes import ImageRequest
    assert ImageRequest.model_fields["user_id"].default is None


@pytest.mark.asyncio
async def test_user_scope_rejects_non_string_identity_payload():
    body = b'{"user_id":12345,"prompt":"test"}'
    with pytest.raises(HTTPException) as error:
        await enforce_user_scope(make_request(method="POST", body=body), "user-a")
    assert error.value.status_code == 403


def test_all_nine_capability_routers_bind_request_identity_guard():
    from app.api.dependencies.auth import get_current_user_id
    from app.api.dependencies.user_scope import enforce_user_scope
    from app.api.routes import (
        business_routes,
        code_lab_routes,
        creator_routes,
        dream_routes,
        image_lab_routes,
        life_coach_routes,
        smart_home_routes,
        study_routes,
    )

    guarded_routers = (
        business_routes.router,
        code_lab_routes.router,
        creator_routes.router,
        dream_routes.router,
        image_lab_routes.router,
        life_coach_routes.router,
        smart_home_routes.router,
        study_routes.router,
    )
    for router in guarded_routers:
        assert any(
            getattr(dependency, "dependency", None) is enforce_user_scope
            for dependency in router.dependencies
        ), f"{router.prefix} is missing enforce_user_scope"

    # PASS/task manager uses explicit token-derived principal dependencies
    # rather than a router-level user_scope dependency.
    from fastapi.routing import APIRoute
    from app.api.routes.task_manager_routes import router as pass_router

    protected_paths = {
        "/api/pass/tasks/create",
        "/api/pass/tasks",
        "/api/pass/tasks/complete",
        "/api/pass/tasks/reopen",
        "/api/pass/dashboard",
        "/api/pass/habits",
        "/api/pass/habits/track",
    }
    registered = {
        route.path: route
        for route in pass_router.routes
        if isinstance(route, APIRoute) and route.path in protected_paths
    }
    assert set(registered) == protected_paths
    for path, route in registered.items():
        assert any(
            dependency.call is get_current_user_id
            for dependency in route.dependant.dependencies
        ), f"{path} is missing token-derived user identity"
