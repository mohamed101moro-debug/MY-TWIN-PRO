"""Owner-scoped Home Assistant v1 adapter. No simulation or success fallback."""
import logging
import hmac
import os
import re
from urllib.parse import urlparse

import aiohttp

logger = logging.getLogger("smart_home.device_controllers")

HOME_ASSISTANT_URL = os.getenv("HOME_ASSISTANT_URL", "").rstrip("/")
HOME_ASSISTANT_TOKEN = os.getenv("HOME_ASSISTANT_TOKEN", "")
HOME_ASSISTANT_OWNER_USER_ID = os.getenv("HOME_ASSISTANT_OWNER_USER_ID", "")
HOME_ASSISTANT_ALLOWED_ENTITY_IDS = {
    item.strip()
    for item in os.getenv("HOME_ASSISTANT_ALLOWED_ENTITY_IDS", "").split(",")
    if item.strip()
}

ALLOWED_SERVICES = {
    "light.turn_on", "light.turn_off", "light.toggle",
    "switch.turn_on", "switch.turn_off", "switch.toggle",
    "climate.set_temperature", "climate.set_hvac_mode",
    "climate.turn_on", "climate.turn_off",
    "fan.turn_on", "fan.turn_off", "fan.set_percentage",
    "cover.open_cover", "cover.close_cover", "cover.stop_cover",
    "cover.set_cover_position",
    "lock.lock", "lock.unlock",
    "media_player.media_play", "media_player.media_pause",
    "media_player.volume_set",
}
ENTITY_ID_RE = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")


def is_home_assistant_owner(user_id: str | None) -> bool:
    return bool(HOME_ASSISTANT_OWNER_USER_ID and user_id and hmac.compare_digest(str(user_id).lower(), HOME_ASSISTANT_OWNER_USER_ID.lower()))


def _configured() -> bool:
    if not HOME_ASSISTANT_URL or not HOME_ASSISTANT_TOKEN:
        return False
    parsed = urlparse(HOME_ASSISTANT_URL)
    if parsed.scheme != "https":
        return False
    return bool(parsed.netloc and HOME_ASSISTANT_ALLOWED_ENTITY_IDS)


def _entity_allowed(entity_id: str) -> bool:
    if not isinstance(entity_id, str) or not ENTITY_ID_RE.fullmatch(entity_id):
        return False
    return bool(HOME_ASSISTANT_ALLOWED_ENTITY_IDS) and entity_id in HOME_ASSISTANT_ALLOWED_ENTITY_IDS


def _validate_service_payload(service: str, data: dict) -> bool:
    if not isinstance(data, dict):
        return False
    allowed_keys = {
        "brightness", "rgb_color", "color_temp", "temperature", "hvac_mode",
        "percentage", "volume_level", "position",
    }
    if set(data) - allowed_keys:
        return False
    try:
        if service == "climate.set_temperature":
            value = data.get("temperature")
            return isinstance(value, (int, float)) and not isinstance(value, bool) and 5 <= float(value) <= 35 and len(data) == 1
        if service == "climate.set_hvac_mode":
            return data.get("hvac_mode") in {"off", "heat", "cool", "auto", "dry", "fan_only"} and len(data) == 1
        if service == "fan.set_percentage":
            value = data.get("percentage")
            return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= float(value) <= 100 and len(data) == 1
        if service == "media_player.volume_set":
            value = data.get("volume_level")
            return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= float(value) <= 1 and len(data) == 1
        if service == "cover.set_cover_position":
            value = data.get("position")
            return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= float(value) <= 100 and len(data) == 1
        if service == "light.turn_on":
            if "brightness" in data and (not isinstance(data["brightness"], (int, float)) or isinstance(data["brightness"], bool) or not 0 <= float(data["brightness"]) <= 255):
                return False
            if "color_temp" in data and (not isinstance(data["color_temp"], (int, float)) or isinstance(data["color_temp"], bool) or not 153 <= float(data["color_temp"]) <= 500):
                return False
            if "rgb_color" in data:
                rgb = data["rgb_color"]
                if not isinstance(rgb, list) or len(rgb) != 3 or any(not isinstance(x, (int, float)) or isinstance(x, bool) or not 0 <= float(x) <= 255 for x in rgb):
                    return False
            return True
        return not data
    except (TypeError, ValueError, OverflowError):
        return False


async def _request(method: str, path: str, user_id: str, json_data=None):
    if not is_home_assistant_owner(user_id) or not _configured():
        return None
    timeout = aiohttp.ClientTimeout(total=4)
    headers = {
        "Authorization": f"Bearer {HOME_ASSISTANT_TOKEN}",
        "Content-Type": "application/json",
    }
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.request(
                method,
                f"{HOME_ASSISTANT_URL}/api/{path.lstrip('/')}",
                headers=headers,
                json=json_data,
            ) as response:
                if response.status not in (200, 201):
                    logger.warning("Home Assistant request rejected (%s)", response.status)
                    return None
                if response.content_type == "application/json":
                    return await response.json()
                return True
    except Exception as exc:
        logger.warning("Home Assistant request failed (%s)", type(exc).__name__)
        return None


async def ha_check_connection(user_id: str) -> bool:
    result = await _request("GET", "config", user_id)
    return isinstance(result, dict) and bool(result.get("version"))


async def ha_get_all_devices(user_id: str) -> list:
    result = await _request("GET", "states", user_id)
    return result if isinstance(result, list) else []


async def ha_get_state(user_id: str, entity_id: str):
    if not _entity_allowed(entity_id):
        return None
    result = await _request("GET", f"states/{entity_id}", user_id)
    return result if isinstance(result, dict) else None


async def ha_call_service(user_id: str, service: str, entity_id: str, data: dict | None = None) -> bool:
    if not is_home_assistant_owner(user_id):
        return False
    if not _entity_allowed(entity_id) or service not in ALLOWED_SERVICES:
        return False
    action_data = {} if data is None else data
    if not isinstance(action_data, dict):
        return False
    domain = entity_id.split(".", 1)[0]
    service_domain, service_name = service.split(".", 1)
    if domain != service_domain or not _validate_service_payload(service, action_data):
        return False
    payload = {"entity_id": entity_id, **action_data}
    result = await _request("POST", f"services/{domain}/{service_name}", user_id, payload)
    return result is not None and result is not False


async def discover_devices(user_id: str) -> list:
    """Return only entities for the single explicitly configured HA owner."""
    if not is_home_assistant_owner(user_id):
        return []
    states = await ha_get_all_devices(user_id)
    devices = []
    for state in states:
        if not isinstance(state, dict):
            continue
        entity_id = state.get("entity_id")
        if not _entity_allowed(entity_id):
            continue
        attrs = state.get("attributes") or {}
        devices.append({
            "entity_id": entity_id,
            "name": str(attrs.get("friendly_name") or entity_id)[:120],
            "domain": entity_id.split(".", 1)[0],
            "area_id": str(attrs.get("area_id") or "")[:80],
            "state": str(state.get("state") or "unknown")[:40],
        })
    return devices


def connection_status(user_id: str) -> dict:
    owner = is_home_assistant_owner(user_id)
    configured = owner and _configured()
    return {
        "platform": "home_assistant",
        "configured": configured,
        "authorized_owner": owner,
        "connected": False,
        "mode": "awaiting_owner_configuration" if not owner else (
            "configured" if configured else "awaiting_https_url_and_token"
        ),
    }
