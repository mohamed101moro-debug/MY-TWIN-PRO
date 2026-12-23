"""Central API router registry with deterministic, duplicate-safe registration."""
from __future__ import annotations

import importlib
import logging

from fastapi import APIRouter

logger = logging.getLogger("routes")
api_router = APIRouter()
_registered_router_ids: set[int] = set()


def _include_router_once(router: APIRouter) -> None:
    """Register a router object once even when legacy registries overlap."""
    router_id = id(router)
    if router_id in _registered_router_ids:
        return
    api_router.include_router(router)
    _registered_router_ids.add(router_id)


from app.api.routes import auth, chat, memories, profile, goals, relationship, self_routes, twin_state_routes, awareness_routes, projects, stats, recommendations, vision_routes, stt_routes, tts_routes
from app.api.routes import study_routes, code_lab_routes, business_routes
from app.api.routes import creator_routes, dream_routes, life_coach_routes
from app.api.routes import image_lab_routes, smart_home_routes, task_manager_routes
from app.api.routes import economy_routes, ads, billing, billing_routes, referral
from app.api.routes import perception_snapshot, push, system_routes
from app.api.routes import challenge_routes, twin_eye_ai, agent_approvals, consent_routes, agent_task_runs
from app.infrastructure.integrations import telegram_webhook

for _module in (
    auth, chat, memories, profile, goals, relationship, self_routes, twin_state_routes, awareness_routes, projects, stats, recommendations, vision_routes, stt_routes, tts_routes, study_routes, code_lab_routes, business_routes, billing_routes,
    creator_routes, dream_routes, life_coach_routes, image_lab_routes,
    smart_home_routes, task_manager_routes, economy_routes, ads, billing,
    referral, push, perception_snapshot, system_routes, challenge_routes,
    twin_eye_ai, agent_approvals, consent_routes, agent_task_runs, telegram_webhook,
):
    _include_router_once(_module.router)

# Legacy/optional routers remain isolated: one unavailable module cannot prevent
# the core API from starting, and overlapping lists cannot duplicate endpoints.
_OPTIONAL_ROUTER_MODULES = (
    "feedback", "graph_routes", "fingerprint_routes", "passport_routes",
    "awareness_score_routes", "consciousness_routes", "meta_routes",
    "onboarding", "account", "admin", "ai_trainer_routes", "avatar_routes", "sync_routes",
    "tts",
    "relationship_economy_routes", "dev",
    "study_routes", "creator_routes", "dream_routes", "image_lab_routes",
    "task_manager_routes", "smart_home_routes",
)
for _name in _OPTIONAL_ROUTER_MODULES:
    try:
        _module = importlib.import_module(f"app.api.routes.{_name}")
        _router = getattr(_module, "router", None)
        if _router is not None:
            _include_router_once(_router)
    except Exception as exc:
        logger.warning("Optional router %s skipped (%s)", _name, type(exc).__name__)

for _name in ("ritual_routes", "files"):
    try:
        _module = importlib.import_module(f"app.api.routes.{_name}")
        _router = getattr(_module, "router", None)
        if _router is not None:
            _include_router_once(_router)
    except Exception as exc:
        if _name in {"ritual_routes", "files"}:
            raise
        logger.warning("Optional router %s skipped (%s)", _name, type(exc).__name__)
