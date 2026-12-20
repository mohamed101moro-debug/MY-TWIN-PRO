"""Smart Home production safety: owner scope, no simulation, and no false success."""
from unittest.mock import AsyncMock

import pytest

from app.features.smart_home import device_controllers as devices


@pytest.mark.asyncio
async def test_unconfigured_home_assistant_never_reports_device_discovery_or_success(monkeypatch):
    monkeypatch.setattr(devices, "HOME_ASSISTANT_OWNER_USER_ID", "owner-a")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_URL", "")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_TOKEN", "")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_ALLOWED_ENTITY_IDS", {"light.living_room"})

    assert await devices.discover_devices("owner-a") == []
    assert await devices.ha_check_connection("owner-a") is False
    assert await devices.ha_call_service("owner-a", "light.turn_on", "light.living_room") is False
    assert await devices.ha_get_state("owner-a", "light.living_room") is None
    assert devices.connection_status("owner-a")["configured"] is False


@pytest.mark.asyncio
async def test_home_assistant_rejects_unknown_service_mismatched_entity_and_bad_payload(monkeypatch):
    monkeypatch.setattr(devices, "HOME_ASSISTANT_OWNER_USER_ID", "owner-a")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_URL", "https://home-assistant.example")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_TOKEN", "test-token")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_ALLOWED_ENTITY_IDS", {"light.office", "climate.office"})
    request = AsyncMock(return_value=True)
    monkeypatch.setattr(devices, "_request", request)

    assert await devices.ha_call_service("owner-a", "light.delete_everything", "light.office") is False
    assert await devices.ha_call_service("owner-a", "switch.turn_on", "light.office") is False
    assert await devices.ha_call_service("owner-a", "light.turn_on", "light/office") is False
    assert await devices.ha_call_service("owner-a", "climate.set_temperature", "climate.office", {"temperature": 60}) is False
    request.assert_not_awaited()


@pytest.mark.asyncio
async def test_non_owner_cannot_discover_read_or_control_configured_home(monkeypatch):
    monkeypatch.setattr(devices, "HOME_ASSISTANT_OWNER_USER_ID", "owner-a")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_URL", "https://home-assistant.example")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_TOKEN", "test-token")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_ALLOWED_ENTITY_IDS", {"light.office"})
    class UnexpectedSession:
        def __init__(self, *_args, **_kwargs):
            raise AssertionError("non-owner request must be rejected before network access")

    monkeypatch.setattr(devices.aiohttp, "ClientSession", UnexpectedSession)

    assert await devices.discover_devices("owner-b") == []
    assert await devices.ha_check_connection("owner-b") is False
    assert await devices.ha_get_state("owner-b", "light.office") is None
    assert await devices.ha_call_service("owner-b", "light.turn_on", "light.office") is False


def test_connection_status_does_not_disclose_configuration_to_other_users(monkeypatch):
    monkeypatch.setattr(devices, "HOME_ASSISTANT_OWNER_USER_ID", "owner-a")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_URL", "https://home-assistant.example")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_TOKEN", "test-token")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_ALLOWED_ENTITY_IDS", {"light.office"})

    owner = devices.connection_status("owner-a")
    other = devices.connection_status("owner-b")

    assert owner["authorized_owner"] is True
    assert owner["configured"] is True
    assert other["authorized_owner"] is False
    assert other["configured"] is False


def test_home_assistant_requires_non_empty_explicit_entity_allowlist(monkeypatch):
    monkeypatch.setattr(devices, "HOME_ASSISTANT_OWNER_USER_ID", "owner-a")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_URL", "https://home-assistant.example")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_TOKEN", "test-token")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_ALLOWED_ENTITY_IDS", set())

    assert devices._configured() is False
    assert devices._entity_allowed("light.office") is False

    monkeypatch.setattr(devices, "HOME_ASSISTANT_ALLOWED_ENTITY_IDS", {"light.office"})
    assert devices._configured() is True
    assert devices._entity_allowed("light.office") is True
    assert devices._entity_allowed("light.bedroom") is False


@pytest.mark.asyncio
async def test_home_assistant_service_boundary_rejects_non_object_data(monkeypatch):
    monkeypatch.setattr(devices, "HOME_ASSISTANT_OWNER_USER_ID", "owner-a")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_URL", "https://home-assistant.example")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_TOKEN", "test-token")
    monkeypatch.setattr(devices, "HOME_ASSISTANT_ALLOWED_ENTITY_IDS", {"light.office"})

    class UnexpectedSession:
        def __init__(self, *_args, **_kwargs):
            raise AssertionError("invalid payload must be rejected before network access")

    monkeypatch.setattr(devices.aiohttp, "ClientSession", UnexpectedSession)
    assert await devices.ha_call_service("owner-a", "light.turn_on", "light.office", []) is False
