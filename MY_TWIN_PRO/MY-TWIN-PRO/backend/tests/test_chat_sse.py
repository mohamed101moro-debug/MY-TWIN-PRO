import asyncio
import json

import pytest
from fastapi.responses import StreamingResponse

from app.api.routes import chat as chat_routes
from app.twin_brain.unified_brain import unified_brain


@pytest.mark.asyncio
async def test_chat_sse_streams_tokens_before_final_envelope(monkeypatch):
    async def no_daily_cap(*_args, **_kwargs):
        return None

    async def fake_process(*_args, on_token=None, **_kwargs):
        text = ("A" * 70) + ("B" * 10)
        await on_token("A" * 70)
        await on_token("B" * 10)
        return {
            "reply": text,
            "emotion": "neutral",
            "intensity": 0.3,
            "bond_level": 10,
            "phase": "trusted",
            "limits": {"can_send": True, "remaining": 5},
        }

    async def fake_energy(*_args, **_kwargs):
        return {"response_behavior": {"max_length": 600}}

    async def noop(*_args, **_kwargs):
        return None

    async def dispatch(*_args, **_kwargs):
        return {}

    monkeypatch.setattr("app.features.economy.tier_gate.assert_daily_cap", no_daily_cap)
    monkeypatch.setattr(chat_routes, "get_db", lambda: object())
    monkeypatch.setattr(unified_brain, "process", fake_process)

    from app.engine.energy.twin_energy_engine import twin_energy_engine
    monkeypatch.setattr(twin_energy_engine, "get_energy_state", fake_energy)
    monkeypatch.setattr(twin_energy_engine, "consume_interaction", noop)

    from app.core.soul_core import soul_kernel
    monkeypatch.setattr(soul_kernel, "dispatch", dispatch)

    from app.twin_state import event_store
    async def append_event(*_args, **_kwargs):
        return {"first": False}
    monkeypatch.setattr(event_store, "append_event", append_event)
    monkeypatch.setattr(event_store, "bump_identity", noop)
    monkeypatch.setattr(event_store, "get_timeline", lambda *_args, **_kwargs: [])

    response = await chat_routes.chat_stream(
        chat_routes.ChatRequest(message="اختبار بث حقيقي"),
        user_id="authenticated-user",
        tier="free",
    )
    assert isinstance(response, StreamingResponse)

    raw = b""
    async for chunk in response.body_iterator:
        raw += chunk if isinstance(chunk, bytes) else str(chunk).encode()

    lines = [line[6:] for line in raw.decode().splitlines() if line.startswith("data: ")]
    events = [json.loads(line) if line != "[DONE]" else line for line in lines]
    token_positions = [i for i, event in enumerate(events) if isinstance(event, dict) and event.get("type") == "token"]
    final_positions = [i for i, event in enumerate(events) if isinstance(event, dict) and event.get("type") == "final"]

    assert len(token_positions) >= 2
    assert final_positions and max(token_positions) < final_positions[0]
    assert events[-1] == "[DONE]"
    assert events[final_positions[0]]["result"]["reply"] == ("A" * 70) + ("B" * 10)
