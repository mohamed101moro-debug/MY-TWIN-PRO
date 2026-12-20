from types import SimpleNamespace

import pytest

from app.api.routes import chat as chat_routes
from app.core.soul_core import soul_kernel


@pytest.mark.asyncio
async def test_chat_does_not_retry_direct_brain_after_kernel_pipeline_error(monkeypatch):
    async def no_daily_cap(*_args, **_kwargs):
        return None

    async def failed_dispatch(_event):
        return {"error": "dispatch_timeout"}

    monkeypatch.setattr(
        "app.features.economy.tier_gate.assert_daily_cap",
        no_daily_cap,
    )
    monkeypatch.setattr(soul_kernel, "state", SimpleNamespace(value="active"))
    monkeypatch.setattr(soul_kernel, "dispatch", failed_dispatch)

    from app.twin_brain.unified_brain import unified_brain
    calls = {"count": 0}

    async def forbidden_fallback(*_args, **_kwargs):
        calls["count"] += 1
        raise AssertionError("direct brain fallback must not run after a kernel attempt")

    monkeypatch.setattr(unified_brain, "process", forbidden_fallback)

    response = await chat_routes.chat(
        chat_routes.ChatRequest(message="اختبار منع التكرار"),
        user_id="authenticated-user",
        tier="free",
    )

    assert response is not None
    assert calls["count"] == 0
