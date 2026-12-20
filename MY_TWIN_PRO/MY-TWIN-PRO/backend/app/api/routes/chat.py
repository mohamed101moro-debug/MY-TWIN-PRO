"""CHAT v12 — routed through Soul Kernel (fallback direct brain) + envelope v2."""
import logging, uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict, Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from app.api.dependencies.auth import get_current_user_id, get_user_tier
from app.safety.safety_layer import validate_response, audit_entry
from app.core.living_messages import FAILURE, ENERGY
from app.core.response_envelope import build_envelope
from app.infrastructure.database.supabase_client import get_db
logger = logging.getLogger("chat_routes")
router = APIRouter(prefix="/api", tags=["chat"])
class ChatRequest(BaseModel):
    message: str = ""
    history: List[Dict[str, str]] = []
    lang: str = "ar"
    use_voice: bool = False
    perception: Optional[Dict] = None
    device_info: Optional[Dict] = None
    requested_capability: Optional[Literal['study', 'dream', 'business', 'creator', 'code_lab', 'image_lab', 'smart_home', 'task_manager', 'life_coach']] = None
SILENCE_MS = {"sadness": 2200, "fear": 1600, "anger": 2500, "joy": 800}
async def _opening(user_id: str, phase: str) -> str:
    try:
        last = get_db().table("working_memory").select("created_at").eq("user_id", user_id).order("created_at", desc=True).limit(1).execute()
        days = (datetime.now(timezone.utc) - datetime.fromisoformat(last.data[0]["created_at"])).days if last.data else 0
    except Exception:
        last, days = None, 0
    if phase == "stranger" or not (last and last.data): return "أهلًا. أنا هنا. لنبدأ التعارف بهدوء."
    if days >= 30: return "مرّ وقت طويل. أنا سعيد بوجودك هنا."
    if days >= 7: return "مرّت أيام. أنا هنا، بنفس الذاكرة."
    return "أهلًا بعودتك."
@router.post("/chat")
async def chat(req: ChatRequest, user_id: str = Depends(get_current_user_id), tier: str = Depends(get_user_tier)):
    rid = uuid.uuid4().hex[:12]
    message = (req.message or "").strip()
    if not message:
        from app.twin_state.relationship_service import load as load_rel
        try: phase = (await load_rel(user_id)).get("stage", "stranger")
        except Exception: phase = "stranger"
        base = {"reply": await _opening(user_id, phase), "emotion": "neutral", "intensity": 0.3,
                "bond_level": 0, "phase": phase, "silence_ms": 1200, "limits": {"can_send": True, "remaining": 0}}
        try:
            from app.twin_state.internal_state import twin_internal_state as _t
            _st = await _t.get_state(user_id)
            _pq = (_st.get("pending_questions") or [])
            if _pq:
                base["reply"] += "\n\n" + str(_pq[-1])
        except Exception:
            pass
        return build_envelope(base, rid)
    if req.requested_capability:
        from app.core.capability_gate import can_use_capability
        gate = await can_use_capability(user_id, tier, req.requested_capability)
        if not gate["allowed"]:
            if gate["reason"] == "energy_low":
                denial = ENERGY["exhausted"]
            elif gate["reason"] == "service_unavailable":
                denial = "هذه القدرة غير متاحة مؤقتًا. حاول مرة أخرى لاحقًا."
            else:
                denial = "هذه القدرة غير متاحة ضمن باقتك الحالية."
            return build_envelope({
                "reply": denial,
                "emotion": "neutral",
                "intensity": 0.2,
                "bond_level": 0,
                "phase": "capability_locked",
                "silence_ms": 0,
                "limits": {"can_send": True, "remaining": 0},
                "capability_denied": True,
                "capability_reason": gate["reason"],
            }, rid)
    try:
        from app.features.economy.tier_gate import assert_daily_cap
        await assert_daily_cap(user_id, get_db())
    except ImportError:
        pass

    res = None
    kernel_attempted = False
    try:
        from app.core.soul_core import soul_kernel, SoulEvent
        if soul_kernel.state.value == "active":
            kernel_attempted = True
            res = await soul_kernel.dispatch(SoulEvent("user_message", {
                "user_id": user_id, "message": message, "lang": req.lang,
                "perception": req.perception, "history": req.history,
                "device_info": req.device_info, "tier": tier}, user_id=user_id, source="chat"))
            if not isinstance(res, dict) or res.get("error") or not res.get("reply"):
                logger.error("[%s] canonical interaction pipeline failed (%s)", rid,
                             (res or {}).get("error", "empty_pipeline_result") if isinstance(res, dict) else "invalid_result")
                return build_envelope({"reply": FAILURE["still_here"], "emotion": "neutral", "intensity": 0.2,
                    "silence_ms": 1200, "limits": {"can_send": True, "remaining": 0}}, rid)
    except Exception as e:
        if kernel_attempted:
            logger.error("[%s] canonical interaction pipeline raised (%s)", rid, type(e).__name__)
            return build_envelope({"reply": FAILURE["still_here"], "emotion": "neutral", "intensity": 0.2,
                "silence_ms": 1200, "limits": {"can_send": True, "remaining": 0}}, rid)
        logger.warning("[%s] kernel unavailable; using the single direct brain fallback (%s)", rid, type(e).__name__)

    if not kernel_attempted:
        try:
            from app.twin_brain.unified_brain import unified_brain
            res = await unified_brain.process(user_id, message, req.lang, perception=req.perception,
                history=req.history, device_info=req.device_info, tier=tier)
        except Exception as e:
            logger.error("[%s] brain fallback failed (%s)", rid, type(e).__name__)
            return build_envelope({"reply": FAILURE["still_here"], "emotion": "neutral", "intensity": 0.2,
                "silence_ms": 1200, "limits": {"can_send": True, "remaining": 0}}, rid)
    reply = res.get("reply", "")
    safety = validate_response(reply, message)
    if safety.action == "regenerate":
        logger.warning(f"[{rid}] {audit_entry(safety, rid)}")
        reply = "دعني أصغِ بشكل أدق. أنا معك، وأفهم ما تشاركه."
    elif safety.action == "crisis" and safety.notes:
        reply = reply + "\n\n" + safety.notes[0]
    limits = res.get("limits", {})
    if not limits.get("can_send", True):
        reply = ENERGY["exhausted"] + "\nيمكنك منحي انتعاشًا أو ترقيتي لأبقى بكامل حضوري."
    try:
        from app.engine.energy.twin_energy_engine import twin_energy_engine
        _eb = await twin_energy_engine.get_energy_state(user_id, tier, int(res.get("bond_level", 50) or 50), device_battery=(req.device_info or {}).get("battery_level"))
        _rb = _eb.get("response_behavior") or {}
        _ml = int(_rb.get("max_length") or 600)
        if len(reply) > _ml:
            reply = reply[:_ml].rsplit(" ", 1)[0] + " …"
        if _eb.get("is_low_energy") and _rb.get("should_suggest_rest"):
            reply += "\n(طاقتي منخفضة قليلًا الآن؛ انتعاشٌ أو ترقية يعيدان كامل حضوري.)"
        import asyncio as _a3
        _a3.create_task(twin_energy_engine.consume_interaction(user_id, float(res.get("intensity") or 0.5)))
    except Exception:
        pass
    res["reply"] = reply
    try:
        import asyncio as _a
        from app.core.soul_core import soul_kernel, SoulEvent
        _a.create_task(soul_kernel.dispatch(SoulEvent("interaction_complete",
            {"user_id": user_id, "message": message, "reply": reply, "emotion": res.get("emotion")},
            user_id=user_id, source="chat")))
    except Exception:
        pass
    try:
        from app.twin_state.event_store import append_event, bump_identity
        from app.twin_state.experience_engine import experience_engine
        import asyncio as _a2
        async def _log_life():
            ev = await append_event(user_id, "Experience", {"emotion": res.get("emotion"), "importance": int(40 + (res.get("intensity") or 0.5) * 40)})
            if ev.get("first"):
                await bump_identity(user_id, "first_experience", "أول تجربة مشتركة")
            if not kernel_attempted:
                await experience_engine.process_event(user_id, {"type": "message", "content": message[:200], "emotion": res.get("emotion"), "importance": int(40 + (res.get("intensity") or 0.5) * 40)})
                try:
                    from app.twin_state.working_memory import working_memory
                    await working_memory.add_interaction(user_id, message, reply, res.get("emotion") or "neutral")
                except Exception:
                    logger.warning("[%s] fallback working-memory write failed", rid)
                try:
                    from app.memory.archive.raw_archive import archive_message
                    await archive_message(user_id, message, "user", {"primary": res.get("emotion"), "intensity": res.get("intensity")})
                    await archive_message(user_id, reply, "twin", {"primary": res.get("emotion"), "intensity": res.get("intensity")})
                except Exception:
                    logger.warning("[%s] fallback raw archive write failed", rid)
                try:
                    from app.twin_state.world_model import world_model_engine
                    await world_model_engine.update_world(user_id, message, reply)
                except Exception:
                    logger.warning("[%s] fallback world-model update failed", rid)
            try:
                from app.twin_state.event_store import get_timeline
                _evs = await get_timeline(user_id, 12)
                _pred = next((e for e in _evs if e["type"] == "PredictionMade"), None)
                _done = next((e for e in _evs if e["type"] in ("PredictionConfirmed", "PredictionFailed")), None)
                if _pred and (_done is None or _done["ts"] < _pred["ts"]):
                    _ok = (res.get("emotion") or "neutral") == (_pred.get("payload") or {}).get("mood")
                    await append_event(user_id, "PredictionConfirmed" if _ok else "PredictionFailed", {"predicted": (_pred.get("payload") or {}).get("mood"), "actual": res.get("emotion")})
            except Exception:
                pass

        _a2.create_task(_log_life())
    except Exception:
        pass
    res["silence_ms"] = res.get("silence_ms") or SILENCE_MS.get(res.get("emotion"), 1500)
    return build_envelope(res, rid)
