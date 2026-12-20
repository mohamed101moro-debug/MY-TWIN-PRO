import pytest
from unittest.mock import AsyncMock
from fastapi import HTTPException

from app.api.routes import smart_home_routes as routes
from app.features.smart_home import device_controllers as ha
from app.features.tools.tool_executor import tool_executor


@pytest.mark.asyncio
async def test_home_assistant_devices_route_is_owner_bound(monkeypatch):
    monkeypatch.setattr(ha, "connection_status", lambda _user: {
        "authorized_owner": True, "configured": True, "connected": False,
    })
    monkeypatch.setattr(ha, "ha_check_connection", AsyncMock(return_value=True))
    monkeypatch.setattr(ha, "discover_devices", AsyncMock(return_value=[
        {"entity_id": "light.office", "name": "Office", "domain": "light", "state": "off"},
    ]))

    result = await routes.list_home_assistant_devices("owner-a")

    assert result["connection"]["connected"] is True
    assert result["connection"]["device_count"] == 1
    assert result["devices"][0]["entity_id"] == "light.office"


@pytest.mark.asyncio
async def test_home_assistant_device_action_route_only_queues_approval(monkeypatch):
    monkeypatch.setattr(ha, "is_home_assistant_owner", lambda _user: True)
    monkeypatch.setattr(ha, "connection_status", lambda _user: {"configured": True})
    execute = AsyncMock(return_value={
        "status": "approval_required",
        "approval_id": "approval-123",
        "summary": "device action requires approval",
    })
    monkeypatch.setattr(tool_executor, "execute", execute)

    result = await routes.request_home_assistant_action(
        routes.DeviceActionRequest(
            entity_id="light.office",
            service="light.turn_on",
            data={},
        ),
        "owner-a",
        "free",
    )

    assert result["status"] == "approval_required"
    execute.assert_awaited_once()
    assert execute.await_args.args[0] == "device_control"
    assert '"entity_id": "light.office"' in execute.await_args.args[1]


@pytest.mark.asyncio
async def test_home_assistant_device_action_route_rejects_non_owner(monkeypatch):
    monkeypatch.setattr(ha, "is_home_assistant_owner", lambda _user: False)
    with pytest.raises(HTTPException) as error:
        await routes.request_home_assistant_action(
            routes.DeviceActionRequest(entity_id="light.office", service="light.turn_on"),
            "owner-b",
            "free",
        )
    assert error.value.status_code == 403


def test_smart_home_device_discovery_http_uses_authenticated_owner(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.get_current_user_id] = lambda: "owner-a"
    monkeypatch.setattr(ha, "connection_status", lambda user_id: {
        "authorized_owner": user_id == "owner-a",
        "configured": True,
        "connected": False,
    })
    monkeypatch.setattr(ha, "ha_check_connection", AsyncMock(return_value=True))
    monkeypatch.setattr(ha, "discover_devices", AsyncMock(return_value=[
        {"entity_id": "light.office", "name": "Office", "domain": "light", "state": "off"},
    ]))

    with TestClient(app) as client:
        response = client.get("/api/smart-home/devices")

    assert response.status_code == 200
    assert response.json()["devices"][0]["entity_id"] == "light.office"


def test_smart_home_http_rejects_foreign_user_id_in_query(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.get_current_user_id] = lambda: "owner-a"

    with TestClient(app) as client:
        response = client.get("/api/smart-home/status?user_id=owner-b")

    assert response.status_code == 403
    assert response.json()["detail"] == "user_scope_mismatch"
