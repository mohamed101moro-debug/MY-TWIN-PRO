"""CHAT v13 — one canonical UnifiedTwinBrain pipeline with real SSE streaming."""
import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.dependencies.auth import get_current_user_id, get_user_tier
from app.core.living_messages import FAILURE, ENERGY, CRISIS_NOTE
from app.core.response_envelope import build_envelope
from app.infrastructure.database.supabase_client import get_db
from app.safety.safety_layer import validate_response

logger = logging.getLogger("chat_routes")
router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field("", max_length=2000)
    history: List[Dict[str, str]] = Field(default_factory=list, max_length=20)
    lang: str = Field("ar", max_length=8)
    use_voice: bool = False
    perception: Optional[Dict] = Field(None, max_length=30)
    device_info: Optional[Dict] = Field(None, max_length=30)
    requested_capability: Optional[Literal[
        "study", "dream", "business", "creator", "code_lab",
        "image_lab", "smart_home", "task_manager", "life_coach",
    ]] = None


SILENCE_MS = {"sadness": 2200, "fear": 1600, "anger": 2500, "joy": 800}
SAFE_REPLACEMENT = "دعني أصغِ بشكل أدق. أنا معك، وأفهم ما تشاركه."


async def _opening(user_id: str, phase: str) -> str:
    try:
        last = get_db().table("working_memory").select("created_at").eq(
            "user_id", user_id
        ).order("created_at", desc=True).limit(1).execute()
        days = (
            datetime.now(timezone.utc) - datetime.fromisoformat(last.data[0]["created_at"])
        ).days if last.data else 0
    except Exception:
        last, days = None, 0
    if phase == "stranger" or not (last and last.data):
        return "أهلًا. أنا هنا. لنبدأ التعارف بهدوء."
    if days >= 30:
        return "مرّ وقت طويل. أنا سعيد بوجودك هنا."
    if days >= 7:
        return "مرّت أيام. أنا هنا، بنفس الذاكرة."
    return "أهلًا بعودتك."


async def _preflight(req: ChatRequest, user_id: str, tier: str, request_id: str):
    message = (req.message or "").strip()
    if not message:
        from app.twin_state.relationship_service import load as load_rel
        try:
            phase = (await load_rel(user_id)).get("stage", "stranger")
        except Exception:
            phase = "stranger"
        base = {
            "reply": await _opening(user_id, phase),
            "emotion": "neutral",
            "intensity": 0.3,
            "bond_level": 0,
            "phase": phase,
            "silence_ms": 1200,
            "limits": {"can_send": True, "remaining": 0},
        }
        try:
            from app.twin_state.internal_state import twin_internal_state
            state = await twin_internal_state.get_state(user_id)
            pending = state.get("pending_questions") or []
            if pending:
                base["reply"] += "\n\n" + str(pending[-1])
        except Exception:
            pass
        return build_envelope(base, request_id)

    # Stop crisis content before any model provider is invoked.
    crisis = validate_response("", message)
    if crisis.action == "crisis":
        return build_envelope({
            "reply": CRISIS_NOTE,
            "emotion": "concern",
            "intensity": 1.0,
            "phase": "crisis_support",
            "silence_ms": 0,
            "limits": {"can_send": True, "remaining": 0},
        }, request_id)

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
            }, request_id)

    from app.features.economy.tier_gate import assert_daily_cap
    await assert_daily_cap(user_id, get_db())
    return None


async def _postprocess(
    result: Dict,
    req: ChatRequest,
    user_id: str,
    message: str,
    request_id: str,
    *,
    streaming: bool = False,
):
    reply = str(result.get("reply") or "")
    safety = validate_response(reply, message)
    if safety.action == "regenerate":
        reply = SAFE_REPLACEMENT
    elif safety.action == "crisis" and safety.notes and safety.notes[0] not in reply:
        reply = reply + "\n\n" + safety.notes[0]

    limits = result.get("limits") or {}
    if not limits.get("can_send", True):
        reply = ENERGY["exhausted"] + "\nيمكنك منحي انتعاشًا أو ترقيتي لأبقى بكامل حضوري."

    try:
        from app.engine.energy.twin_energy_engine import twin_energy_engine
        energy = await twin_energy_engine.get_energy_state(
            user_id,
            result.get("tier") or "free",
            int(result.get("bond_level", 50) or 50),
            device_battery=(req.device_info or {}).get("battery_level"),
        )
        behavior = energy.get("response_behavior") or {}
        max_length = int(behavior.get("max_length") or 600)
        # Do not mutate the already-emitted token stream. Buffered chat keeps
        # the existing energy-aware truncation behavior.
        if not streaming and len(reply) > max_length:
            reply = reply[:max_length].rsplit(" ", 1)[0] + " …"
        if not streaming and energy.get("is_low_energy") and behavior.get("should_suggest_rest"):
            reply += "\n(طاقتي منخفضة قليلًا الآن؛ انتعاشٌ أو ترقية يعيدان كامل حضوري.)"
        asyncio.create_task(
            twin_energy_engine.consume_interaction(
                user_id, float(result.get("intensity") or 0.5)
            )
        )
    except Exception as exc:
        logger.warning("[%s] energy post-processing unavailable (%s)", request_id, type(exc).__name__)

    result["reply"] = reply
    result["silence_ms"] = result.get("silence_ms") or SILENCE_MS.get(result.get("emotion"), 1500)
    result["request_id"] = request_id

    async def record_events():
        try:
            from app.twin_state.event_store import append_event, bump_identity, get_timeline
            event = await append_event(user_id, "Experience", {
                "emotion": result.get("emotion"),
                "importance": int(40 + (result.get("intensity") or 0.5) * 40),
            })
            if event.get("first"):
                await bump_identity(user_id, "first_experience", "أول تجربة مشتركة")
            timeline = await get_timeline(user_id, 12)
            prediction = next((item for item in timeline if item.get("type") == "PredictionMade"), None)
            outcome = next((
                item for item in timeline
                if item.get("type") in ("PredictionConfirmed", "PredictionFailed")
            ), None)
            if prediction and (outcome is None or outcome.get("ts", 0) < prediction.get("ts", 0)):
                predicted = (prediction.get("payload") or {}).get("mood")
                actual = result.get("emotion") or "neutral"
                await append_event(
                    user_id,
                    "PredictionConfirmed" if actual == predicted else "PredictionFailed",
                    {"predicted": predicted, "actual": actual},
                )
        except Exception as exc:
            logger.warning("[%s] event timeline write failed (%s)", request_id, type(exc).__name__)

    asyncio.create_task(record_events())
    try:
        from app.core.soul_core import soul_kernel, SoulEvent
        asyncio.create_task(soul_kernel.dispatch(SoulEvent(
            "interaction_complete",
            {
                "user_id": user_id,
                "message": message,
                "reply": reply,
                "emotion": result.get("emotion"),
            },
            user_id=user_id,
            source="chat",
        )))
    except Exception as exc:
        logger.warning("[%s] reflection event dispatch failed (%s)", request_id, type(exc).__name__)

    return build_envelope(result, request_id)


@router.post("/chat")
async def chat(
    req: ChatRequest,
    user_id: str = Depends(get_current_user_id),
    tier: str = Depends(get_user_tier),
):
    request_id = uuid.uuid4().hex[:12]
    denial = await _preflight(req, user_id, tier, request_id)
    if denial is not None:
        return denial

    try:
        from app.twin_brain.unified_brain import unified_brain
        result = await unified_brain.process(
            user_id,
            req.message.strip(),
            req.lang,
            perception=req.perception,
            history=req.history,
            device_info=req.device_info,
            tier=tier,
        )
    except Exception as exc:
        logger.error("[%s] canonical brain failed (%s)", request_id, type(exc).__name__)
        return build_envelope({
            "reply": FAILURE["still_here"],
            "emotion": "neutral",
            "intensity": 0.2,
            "silence_ms": 1200,
            "limits": {"can_send": True, "remaining": 0},
        }, request_id)

    result["tier"] = tier
    return await _postprocess(result, req, user_id, req.message.strip(), request_id)


@router.post("/chat/stream")
async def chat_stream(
    req: ChatRequest,
    user_id: str = Depends(get_current_user_id),
    tier: str = Depends(get_user_tier),
):
    request_id = uuid.uuid4().hex[:12]
    denial = await _preflight(req, user_id, tier, request_id)

    async def simple_events(envelope):
        reply = str(envelope.get("reply") or "")
        if reply:
            yield "data: " + json.dumps({"type": "token", "text": reply}, ensure_ascii=False) + "\n\n"
        yield "data: " + json.dumps({"type": "final", "result": envelope}, ensure_ascii=False) + "\n\n"
        yield "data: [DONE]\n\n"

    if denial is not None:
        return StreamingResponse(
            simple_events(denial),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    async def events():
        queue: asyncio.Queue = asyncio.Queue()
        pending = ""
        accumulated = ""

        async def on_token(token: str):
            nonlocal pending, accumulated
            accumulated += token
            pending += token
            check = validate_response(accumulated, req.message.strip())
            if check.action != "deliver":
                raise RuntimeError("stream_output_blocked")
            # Hold a 32-character safety look-behind so prohibited phrases are checked
            # before the corresponding tail reaches the client.
            if len(pending) > 32:
                safe_chunk, pending = pending[:-32], pending[-32:]
                await queue.put({"type": "token", "text": safe_chunk})

        async def run_brain():
            try:
                from app.twin_brain.unified_brain import unified_brain
                result = await unified_brain.process(
                    user_id,
                    req.message.strip(),
                    req.lang,
                    perception=req.perception,
                    history=req.history,
                    device_info=req.device_info,
                    tier=tier,
                    on_token=on_token,
                )
                await queue.put({"type": "result", "result": result})
            except Exception as exc:
                error_code = "response_blocked" if str(exc) == "stream_output_blocked" else (
                    "stream_interrupted" if str(exc) == "stream_interrupted" else "streaming_unavailable"
                )
                logger.warning("[%s] streaming request failed (%s)", request_id, type(exc).__name__)
                await queue.put({"type": "error", "code": error_code})
            finally:
                await queue.put(None)

        task = asyncio.create_task(run_brain())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                if item["type"] == "token":
                    yield "data: " + json.dumps(item, ensure_ascii=False) + "\n\n"
                    continue
                if item["type"] == "error":
                    yield "data: " + json.dumps(item, ensure_ascii=False) + "\n\n"
                    yield "data: [DONE]\n\n"
                    return
                if item["type"] == "result":
                    result = item["result"]
                    final_safety = validate_response(str(result.get("reply") or ""), req.message.strip())
                    if final_safety.action == "deliver":
                        if pending:
                            yield "data: " + json.dumps(
                                {"type": "token", "text": pending}, ensure_ascii=False
                            ) + "\n\n"
                    else:
                        safe_reply = (
                            str(final_safety.notes[0])
                            if final_safety.action == "crisis" and final_safety.notes
                            else SAFE_REPLACEMENT
                        )
                        result["reply"] = safe_reply
                        yield "data: " + json.dumps(
                            {"type": "token", "text": safe_reply}, ensure_ascii=False
                        ) + "\n\n"
                    result["tier"] = tier
                    envelope = await _postprocess(
                        result, req, user_id, req.message.strip(), request_id, streaming=True
                    )
                    yield "data: " + json.dumps(
                        {"type": "final", "result": envelope}, ensure_ascii=False
                    ) + "\n\n"
                    yield "data: [DONE]\n\n"
                    return
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
