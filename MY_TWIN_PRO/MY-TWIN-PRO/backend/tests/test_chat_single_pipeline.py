import asyncio

import pytest

from app.api.routes import chat as chat_routes
from app.core.soul_core import soul_kernel
from app.twin_brain.unified_brain import unified_brain


@pytest.mark.asyncio
async def test_chat_uses_one_brain_and_only_dispatches_post_interaction_event(monkeypatch):
    async def no_daily_cap(*_args, **_kwargs):
        return None

    async def fake_process(*_args, **_kwargs):
        return {
            "reply": "رد موحد",
            "emotion": "neutral",
            "intensity": 0.4,
            "bond_level": 10,
            "phase": "trusted",
            "limits": {"can_send": True, "remaining": 5},
        }

    async def fake_energy(*_args, **_kwargs):
        return {"response_behavior": {"max_length": 600}}

    async def noop(*_args, **_kwargs):
        return None

    events = []
    async def dispatch(event):
        events.append(event.name)
        return {}

    monkeypatch.setattr("app.features.economy.tier_gate.assert_daily_cap", no_daily_cap)
    monkeypatch.setattr(chat_routes, "get_db", lambda: object())
    monkeypatch.setattr(unified_brain, "process", fake_process)
    monkeypatch.setattr(soul_kernel, "dispatch", dispatch)

    from app.engine.energy.twin_energy_engine import twin_energy_engine
    monkeypatch.setattr(twin_energy_engine, "get_energy_state", fake_energy)
    monkeypatch.setattr(twin_energy_engine, "consume_interaction", noop)

    from app.twin_state import event_store
    monkeypatch.setattr(event_store, "append_event", noop)
    monkeypatch.setattr(event_store, "bump_identity", noop)
    monkeypatch.setattr(event_store, "get_timeline", lambda *_args, **_kwargs: [])

    response = await chat_routes.chat(
        chat_routes.ChatRequest(message="اختبار المسار الموحد"),
        user_id="authenticated-user",
        tier="free",
    )
    await asyncio.sleep(0)

    assert response is not None
    assert events == ["interaction_complete"]
