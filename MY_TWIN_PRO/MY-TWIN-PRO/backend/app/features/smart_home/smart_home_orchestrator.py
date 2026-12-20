"""
Smart Home Orchestrator v7.0 – المنزل الواعي (Plugin)
=========================================================
يدمج: Environment, Decision, Automation, Predictive, Personality, Memory
"""
import logging
from typing import Dict, Any, List

from app.features.base_plugin import BasePlugin
from app.features.smart_home.environment_engine import environment_engine
from app.features.smart_home.decision_engine import decision_engine
from app.features.smart_home.automation_learning import automation_learning
from app.features.smart_home.predictive_env import predictive_env
from app.features.smart_home.home_personality import home_personality
from app.features.smart_home.environment_memory import environment_memory

logger = logging.getLogger(__name__)

ROUTINE_ACTIONS = {
    "morning": [("light", "light_on"), ("climate", "ac_heat"), ("routine", "news")],
    "work": [("light", "light_off"), ("climate", "ac_off")],
    "evening": [("light", "light_dim"), ("routine", "music")],
    "night": [("light", "light_off"), ("climate", "ac_off"), ("lock", "lock_doors")],
    "travel": [("light", "all_off"), ("climate", "all_off"), ("camera", "cameras_on")],
    "guests": [("light", "light_welcome"), ("routine", "music"), ("climate", "ac_heat")],
}

class SmartHomeOrchestrator(BasePlugin):
    def __init__(self):
        super().__init__(name="SmartHome", version="7.0.0")
        self.environment = environment_engine
        self.decision = decision_engine
        self.automation = automation_learning
        self.predictive = predictive_env
        self.personality = home_personality
        self.memory = environment_memory

    async def _save_to_history(self, user_id: str, command: str, environment: Dict):
        if self._memory_client:
            try:
                await self._memory_client.store_entity("smart_home", user_id, {
                    "title": f"منزل: {command[:50]}",
                    "type": "smart_home",
                    "data": {"command": command, "environment": environment},
                    "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
                    "user_id": user_id
                })
            except Exception as exc:
                logger.warning("Smart-home history write skipped (%s)", type(exc).__name__)
    async def _on_initialize(self):
        await self._inject_dependencies()

    async def _inject_dependencies(self):
        if self._ai_gateway is None or self._memory_client is None:
            raise RuntimeError("smart_home_plugin_not_initialized")
        ai = self._ai_gateway.route
        mem = self._memory_client
        self.decision.ai_route = ai
        self.automation.ai_route = ai
        self.automation.memory_client = mem
        self.predictive.ai_route = ai
        self.environment.memory_client = mem
        self.environment.ai_route = ai
        self.memory.memory_client = mem
        self.memory.ai_route = ai

    @property
    def plugin_id(self) -> str: return "smart_home"
    @property
    def plugin_name_ar(self) -> str: return "البيت الواعي"
    @property
    def plugin_name_en(self) -> str: return "Conscious Home"

    async def process_command(self, user_id: str, command: str, lang: str = "ar") -> Dict:
        await self._inject_dependencies()
        environment = await self.environment.build_world_model(user_id, lang)
        context = {"emotion": "neutral"}
        try:
            from app.memory.emotional.emotional_memory import get_emotional_state_for_response
            state = await get_emotional_state_for_response(user_id, "")
            context["emotion"] = state.get("current_emotion", "neutral") if state else "neutral"
        except Exception as exc:
            logger.warning("Smart-home emotion context unavailable (%s)", type(exc).__name__)

        from app.twin_brain.identity_service import get_identity_context
        twin_context = await get_identity_context(user_id, lang)
        context["mytwin_identity"] = {
            "twin_name": twin_context.get("twin_name"),
            "personality": twin_context.get("personality"),
            "traits": twin_context.get("traits", []),
            "evolution_stage": twin_context.get("evolution_stage"),
        }
        context["relationship"] = {
            "bond_level": twin_context.get("bond_level", 0),
            "stage": twin_context.get("phase", "stranger"),
        }

        decisions = await self.decision.decide(environment, context, command, lang)
        predictions = await self.predictive.predict(environment, lang)
        personality = self.personality.get_environment_for_emotion(context["emotion"])
        await self.automation.log_proposal(user_id, {"command": command, "environment": environment})
        await self.memory.save_state(user_id, environment)
        await self._save_to_history(user_id, command, environment)

        return {
            "command": command,
            "environment": environment,
            "decisions": decisions,
            "predictions": predictions,
            "personality": personality,
            "proposed_action": bool(decisions.get("should_act")),
            "execution_status": "proposal_only",
            "executed": False,
            "requires_device_gateway": True,
        }

    async def get_status(self, user_id: str) -> Dict:
        await self._inject_dependencies()
        environment = await self.environment.build_world_model(user_id)
        patterns = await self.automation.learn_patterns(user_id)
        predictions = await self.predictive.predict(environment)
        from app.features.smart_home.device_controllers import connection_status, ha_check_connection, discover_devices
        device_connection = connection_status(user_id)
        if device_connection["configured"]:
            device_connection["connected"] = await ha_check_connection(user_id)
            devices = await discover_devices(user_id) if device_connection["connected"] else []
            device_connection["device_count"] = len(devices)
        else:
            device_connection["device_count"] = 0
        return {
            "environment": environment,
            "patterns": patterns,
            "predictions": predictions,
            "device_connection": device_connection,
            "execution_mode": "approval_gated" if device_connection.get("connected") else "proposal_only",
        }

    def register_routes(self, app: Any) -> bool:
        try:
            from app.api.routes.smart_home_routes import router
            app.include_router(router)
            return True
        except: return False


smart_home = SmartHomeOrchestrator()
