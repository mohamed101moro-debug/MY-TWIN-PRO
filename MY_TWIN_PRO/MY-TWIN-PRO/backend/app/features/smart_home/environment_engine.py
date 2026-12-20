"""Per-user Home Assistant environment world model backed by TCMA."""
import logging
import os
from typing import Dict, Any, List, Optional
from datetime import datetime
from zoneinfo import ZoneInfo

logger = logging.getLogger("environment_engine")


class EnvironmentEngine:
    """Stateless builder: no cross-user mutable world model is retained."""

    async def build_world_model(self, user_id: str, lang: str = "ar") -> Dict[str, Any]:
        rooms = await self._discover_rooms(user_id)
        city = os.getenv("MYTWIN_DEFAULT_CITY", "Alexandria")[:80]
        weather = await self._get_weather(city, lang)
        now = datetime.now(ZoneInfo("Africa/Cairo"))
        people = await self._get_people(user_id)
        return {
            "rooms": rooms,
            "outdoor": {
                "weather": weather,
                "city": city,
                "time": now.isoformat(),
                "hour": now.hour,
                "season": self._get_season(now.month),
                "is_daytime": 6 <= now.hour < 18,
            },
            "people": people,
        }

    async def _discover_rooms(self, user_id: str) -> Dict[str, Any]:
        """Discover only entities visible to the configured Home Assistant owner."""
        try:
            from app.features.smart_home.device_controllers import discover_devices
            devices = await discover_devices(user_id)
            rooms: Dict[str, Any] = {}
            for device in devices:
                room = str(device.get("area_id") or "unassigned")[:80]
                if room not in rooms:
                    rooms[room] = {"devices": [], "lighting": "unknown", "occupancy": None}
                rooms[room]["devices"].append(device)
                if device.get("domain") == "light" and device.get("state") == "on":
                    rooms[room]["lighting"] = "on"
            return rooms
        except Exception as exc:
            logger.warning("Home Assistant discovery unavailable (%s)", type(exc).__name__)
            return {}

    async def _get_weather(self, city: str, lang: str) -> Dict:
        try:
            from app.features.task_manager.external_services import get_weather
            return await get_weather(city, lang) or {}
        except Exception as exc:
            logger.warning("Environment weather unavailable (%s)", type(exc).__name__)
            return {}

    async def _get_people(self, user_id: str) -> List[Dict]:
        try:
            from app.memory.relationship.person_node import get_person_network
            return await get_person_network(user_id, min_importance=30) or []
        except Exception as exc:
            logger.warning("Environment people context unavailable (%s)", type(exc).__name__)
            return []

    async def get_room_state(self, user_id: str, room: str) -> Dict:
        from app.features.smart_home.environment_memory import environment_memory
        recent = await environment_memory.get_recent_states(user_id, 1)
        if not recent:
            return {}
        state = recent[0].get("state", {})
        return state.get("rooms", {}).get(room, {})

    async def get_outdoor_state(self, user_id: str) -> Dict:
        from app.features.smart_home.environment_memory import environment_memory
        recent = await environment_memory.get_recent_states(user_id, 1)
        if not recent:
            return {}
        return recent[0].get("state", {}).get("outdoor", {})

    def _get_season(self, month: int) -> str:
        if month in (12, 1, 2):
            return "winter"
        if month in (3, 4, 5):
            return "spring"
        if month in (6, 7, 8):
            return "summer"
        return "autumn"


environment_engine = EnvironmentEngine()
