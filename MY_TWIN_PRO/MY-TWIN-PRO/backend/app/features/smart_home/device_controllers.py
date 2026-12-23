"""Home Assistant-only device adapter. No simulated device success is allowed."""
import logging
import os
import re
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger("device_controllers")

HA_URL = os.getenv("HOME_ASSISTANT_URL", "").rstrip("/")
HA_TOKEN = os.getenv("HOME_ASSISTANT_TOKEN", "")

_ENTITY_ID = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")
_ALLOWED_SERVICES = {
    "light.turn_on", "light.turn_off", "light.toggle",
    "switch.turn_on", "switch.turn_off", "switch.toggle",
    "climate.set_temperature", "climate.set_hvac_mode",
    "lock.lock", "lock.unlock",
    "cover.open_cover", "cover.close_cover", "cover.stop_cover",
    "fan.turn_on", "fan.turn_off", "fan.set_percentage",
    "media_player.turn_on", "media_player.turn_off",
    "media_player.media_play", "media_player.media_pause",
    "media_player.volume_set",
}

# Only service-specific parameters are accepted. Target selectors such as
# entity_id/device_id/area_id are never caller-overridable.
_SERVICE_DATA_KEYS = {
    "light.turn_on": {
        "brightness", "brightness_pct", "rgb_color", "xy_color", "hs_color",
        "color_temp_kelvin", "kelvin", "transition", "effect", "flash",
        "color_name", "white", "profile",
    },
    "light.turn_off": {"transition", "flash"},
    "light.toggle": {"transition", "flash"},
    "switch.turn_on": set(),
    "switch.turn_off": set(),
    "switch.toggle": set(),
    "climate.set_temperature": {
        "temperature", "target_temp_high", "target_temp_low", "hvac_mode",
    },
    "climate.set_hvac_mode": {"hvac_mode"},
    "lock.lock": set(),
    "lock.unlock": set(),
    "cover.open_cover": set(),
    "cover.close_cover": set(),
    "cover.stop_cover": set(),
    "fan.turn_on": {"percentage", "preset_mode", "oscillating", "direction"},
    "fan.turn_off": set(),
    "fan.set_percentage": {"percentage"},
    "media_player.turn_on": set(),
    "media_player.turn_off": set(),
    "media_player.media_play": set(),
    "media_player.media_pause": set(),
    "media_player.volume_set": {"volume_level"},
}
_RESERVED_TARGET_KEYS = {"entity_id", "device_id", "area_id", "floor_id", "label_id"}


def _configured() -> bool:
    return bool(HA_URL and HA_TOKEN)


def _valid_entity_id(entity_id: str) -> bool:
    return isinstance(entity_id, str) and bool(_ENTITY_ID.fullmatch(entity_id))


def _headers() -> Dict[str, str]:
    return {"Authorization": f"Bearer {HA_TOKEN}", "Content-Type": "application/json"}


def _classify(entity_id: str) -> str:
    domain = entity_id.partition(".")[0]
    return {
        "light": "light",
        "climate": "climate",
        "lock": "lock",
        "camera": "camera",
        "switch": "switch",
        "media_player": "media",
        "fan": "fan",
        "cover": "cover",
        "sensor": "sensor",
        "binary_sensor": "sensor",
    }.get(domain, "unknown")


async def ha_check_connection() -> bool:
    """Return true only after Home Assistant confirms the authenticated API."""
    if not _configured():
        return False
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(f"{HA_URL}/api/", headers=_headers())
        return response.status_code == 200
    except httpx.HTTPError as exc:
        logger.warning("Home Assistant health check failed (%s)", type(exc).__name__)
        return False


async def discover_devices() -> List[Dict[str, Any]]:
    """Discover real entities from the selected Home Assistant instance only."""
    if not _configured():
        return []
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(f"{HA_URL}/api/states", headers=_headers())
        if response.status_code != 200:
            logger.warning("Home Assistant discovery rejected: HTTP %s", response.status_code)
            return []
        states = response.json()
        if not isinstance(states, list):
            return []
        devices: List[Dict[str, Any]] = []
        for item in states:
            if not isinstance(item, dict):
                continue
            entity_id = item.get("entity_id")
            if not _valid_entity_id(entity_id):
                continue
            attributes = item.get("attributes")
            attributes = attributes if isinstance(attributes, dict) else {}
            devices.append({
                "id": entity_id,
                "name": str(attributes.get("friendly_name") or entity_id)[:160],
                "type": _classify(entity_id),
                "state": str(item.get("state") or "unknown")[:80],
                "source": "home_assistant",
            })
        return devices
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        logger.warning("Home Assistant discovery failed (%s)", type(exc).__name__)
        return []


async def ha_call_service(
    service: str, entity_id: str, data: Optional[Dict[str, Any]] = None
) -> bool:
    """Execute an allow-listed service on a validated entity; never simulate success."""
    if not _configured():
        return False
    if service not in _ALLOWED_SERVICES or not _valid_entity_id(entity_id):
        logger.warning("Rejected unsupported Home Assistant service or entity")
        return False
    domain = service.partition(".")[0]
    if entity_id.partition(".")[0] != domain:
        return False
    if data is not None and not isinstance(data, dict):
        return False
    supplied = data or {}
    if any(not isinstance(key, str) for key in supplied):
        return False
    if _RESERVED_TARGET_KEYS.intersection(supplied):
        return False
    allowed_data_keys = _SERVICE_DATA_KEYS.get(service, set())
    if any(key not in allowed_data_keys for key in supplied):
        return False
    payload: Dict[str, Any] = {"entity_id": entity_id}
    if supplied:
        payload.update(supplied)
    # Defense in depth: the validated entity remains the only target.
    payload["entity_id"] = entity_id
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{HA_URL}/api/services/{service.replace('.', '/', 1)}",
                json=payload,
                headers=_headers(),
            )
        return response.status_code in (200, 201)
    except httpx.HTTPError as exc:
        logger.error("Home Assistant service call failed (%s)", type(exc).__name__)
        return False


async def ha_get_state(entity_id: str) -> Optional[Dict[str, Any]]:
    if not _configured() or not _valid_entity_id(entity_id):
        return None
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{HA_URL}/api/states/{entity_id}", headers=_headers()
            )
        if response.status_code == 200:
            payload = response.json()
            return payload if isinstance(payload, dict) else None
        return None
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Home Assistant state read failed (%s)", type(exc).__name__)
        return None


async def ha_get_all_devices() -> List[Dict[str, Any]]:
    return await discover_devices()


# Legacy direct-vendor adapters are intentionally disabled in v1.
# WLED, ESPHome and MQTT must be integrated through Home Assistant.
COLORS_RGB: Dict[str, List[int]] = {
    "أحمر": [255, 0, 0], "أخضر": [0, 255, 0], "أزرق": [0, 0, 255],
    "بنفسجي": [128, 0, 128], "أصفر": [255, 255, 0],
    "برتقالي": [255, 165, 0], "أبيض": [255, 255, 255],
    "وردي": [255, 20, 147], "سماوي": [0, 255, 255],
    "أبيض دافئ": [255, 200, 150], "أحمر دافئ": [255, 80, 60],
    "أزرق ليلي": [20, 30, 80],
}


async def wled_set_color(color: str, brightness: int = 255, effect: Optional[str] = None) -> bool:
    return False


async def wled_turn_off() -> bool:
    return False


async def wled_get_state() -> Optional[Dict[str, Any]]:
    return None


async def esphome_control(entity_id: str, action: str = "toggle") -> bool:
    return False


async def esphome_get_state(entity_id: str) -> Optional[Dict[str, Any]]:
    return None


async def mqtt_publish(topic: str, payload: str) -> bool:
    return False


def get_connection_status() -> Dict[str, bool]:
    """Expose configuration state only; a real health check is performed asynchronously."""
    return {
        "home_assistant": _configured(),
        "wled": False,
        "esphome": False,
        "mqtt": False,
    }


logger.info("Home Assistant-only device adapter loaded; no simulated actuation enabled.")
