"""Fail-closed lifecycle management for production capability plugins."""
from __future__ import annotations

import importlib
import logging
from typing import Any

logger = logging.getLogger("capability_lifecycle")

REQUIRED_ROUTE_PREFIXES = {
    "study": "/api/study",
    "business": "/api/business",
    "code_lab": "/api/code-lab",
    "creator": "/api/creator",
    "life_coach": "/api/life-coach",
    "dreams": "/api/dreams",
    "smart_home": "/api/smart-home",
    "task_manager": "/api/pass",
    "image_lab": "/api/image-lab",
}

REQUIRED_CAPABILITIES = {
    "study": ("app.features.study.athena_orchestrator", "athena"),
    "business": ("app.features.business.growth_hive_orchestrator", "growth_hive"),
    "code_lab": ("app.features.code_lab.code_lab_orchestrator", "code_lab"),
    "creator": ("app.features.creator.creator_orchestrator", "creator"),
    "life_coach": ("app.features.life_coach.life_coach_orchestrator", "life_coach"),
    "dreams": ("app.features.dreams.dream_orchestrator", "dream_orchestrator"),
    "smart_home": ("app.features.smart_home.smart_home_orchestrator", "smart_home"),
    "task_manager": ("app.features.task_manager.pass_orchestrator", "pass_assistant"),
    "image_lab": ("app.features.image_lab.image_orchestrator", "image_lab"),
}


async def initialize_required_capabilities(
    ai_gateway: Any,
    memory_client: Any,
) -> dict[str, dict[str, str | bool]]:
    """Initialize every product capability and preserve actionable, safe status."""
    status: dict[str, dict[str, str | bool]] = {}
    for capability, (module_name, attribute) in REQUIRED_CAPABILITIES.items():
        try:
            module = importlib.import_module(module_name)
            plugin = getattr(module, attribute)
            initializer = getattr(plugin, "initialize", None)
            if callable(initializer):
                initialized = await initializer(ai_gateway, memory_client)
                if initialized is False:
                    raise RuntimeError("initializer_returned_false")
            else:
                wired = False
                set_ai = getattr(plugin, "set_ai_route", None)
                set_memory = getattr(plugin, "set_memory_client", None)
                if callable(set_ai):
                    set_ai(ai_gateway.route)
                    wired = True
                if callable(set_memory):
                    set_memory(memory_client)
                    wired = True
                if not wired:
                    raise RuntimeError("missing_initialization_contract")
            is_initialized = getattr(plugin, "is_initialized", True)
            if is_initialized is False:
                raise RuntimeError("plugin_reports_not_initialized")
            status[capability] = {"ready": True, "state": "ready"}
            logger.info("Capability %s initialized", capability)
        except Exception as exc:
            status[capability] = {
                "ready": False,
                "state": "failed",
                "error": type(exc).__name__,
            }
            logger.error("Required capability %s failed to initialize (%s)", capability, type(exc).__name__)
    return status


def capability_readiness(status: dict[str, dict[str, str | bool]] | None) -> dict[str, Any]:
    """Return a stable, non-secret readiness summary."""
    current = status or {}
    missing = [name for name in REQUIRED_CAPABILITIES if not current.get(name, {}).get("ready")]
    return {
        "ready": not missing,
        "required": len(REQUIRED_CAPABILITIES),
        "initialized": len(REQUIRED_CAPABILITIES) - len(missing),
        "failed": missing,
        "capabilities": {
            name: {
                "ready": bool(current.get(name, {}).get("ready")),
                "state": str(current.get(name, {}).get("state", "not_started")),
            }
            for name in REQUIRED_CAPABILITIES
        },
    }


def route_registry_readiness(routes: Any) -> dict[str, Any]:
    """Ensure every required capability has a registered FastAPI route."""
    paths = {
        str(getattr(route, "path", ""))
        for route in (routes or [])
        if getattr(route, "path", None)
    }
    missing = [
        capability for capability, prefix in REQUIRED_ROUTE_PREFIXES.items()
        if not any(path == prefix or path.startswith(prefix + "/") for path in paths)
    ]
    return {
        "ready": not missing,
        "required": len(REQUIRED_ROUTE_PREFIXES),
        "registered": len(REQUIRED_ROUTE_PREFIXES) - len(missing),
        "missing": missing,
    }
