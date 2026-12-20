"""Smart Home production safety: never claim execution without a real HA response."""
import pytest

from app.features.smart_home import device_controllers as devices


@pytest.mark.asyncio
async def test_unconfigured_home_assistant_never_reports_device_discovery_or_success(monkeypatch):
    monkeypatch.setattr(devices, "HA_URL", "")
    monkeypatch.setattr(devices, "HA_TOKEN", "")

    assert await devices.discover_devices() == []
    assert await devices.ha_check_connection() is False
    assert await devices.ha_call_service("light.turn_on", "light.living_room") is False
    assert await devices.ha_get_state("light.living_room") is None


@pytest.mark.asyncio
async def test_home_assistant_rejects_unknown_service_and_mismatched_entity_before_network(monkeypatch):
    monkeypatch.setattr(devices, "HA_URL", "https://home-assistant.example")
    monkeypatch.setattr(devices, "HA_TOKEN", "test-token")

    assert await devices.ha_call_service("light.delete_everything", "light.living_room") is False
    assert await devices.ha_call_service("switch.turn_on", "light.living_room") is False
    assert await devices.ha_call_service("light.turn_on", "light/living-room") is False


@pytest.mark.asyncio
async def test_legacy_direct_vendor_adapters_are_disabled_in_v1():
    assert await devices.wled_set_color("أحمر") is False
    assert await devices.wled_turn_off() is False
    assert await devices.esphome_control("light.living_room") is False
    assert await devices.mqtt_publish("mytwin/light", "on") is False


def test_connection_status_only_advertises_selected_home_assistant_platform(monkeypatch):
    monkeypatch.setattr(devices, "HA_URL", "https://home-assistant.example")
    monkeypatch.setattr(devices, "HA_TOKEN", "test-token")

    assert devices.get_connection_status() == {
        "home_assistant": True,
        "wled": False,
        "esphome": False,
        "mqtt": False,
    }
