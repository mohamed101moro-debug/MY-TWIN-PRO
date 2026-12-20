"""Contract tests proving /api/chat/stream emits real SSE token events."""
import pytest
from unittest.mock import AsyncMock

from app.api.routes import chat as chat_routes


@pytest.mark.asyncio
async def test_chat_stream_emits_incremental_tokens_before_final(monkeypatch):
    monkeypatch.setattr(chat_routes, "_preflight", AsyncMock(return_value=None))
    monkeypatch.setattr(
        chat_routes,
        "_postprocess",
        AsyncMock(return_value={"reply": "This is a safe streaming response.", "request_id": "test"}),
    )

    class Brain:
        async def process(self, *args, on_token=None, **kwargs):
            chunks = [
                "This is an incremental ",
                "streaming response that ",
                "arrives in several chunks.",
            ]
            for chunk in chunks:
                await on_token(chunk)
            return {
                "reply": "".join(chunks),
                "emotion": "neutral",
                "intensity": 0.2,
                "limits": {"can_send": True, "remaining": 10},
            }

    monkeypatch.setattr("app.twin_brain.unified_brain.unified_brain", Brain())
    response = await chat_routes.chat_stream(
        chat_routes.ChatRequest(message="Say hello safely."),
        user_id="owner-a",
        tier="free",
    )

    assert response.media_type == "text/event-stream"
    events = []
    async for chunk in response.body_iterator:
        events.append(chunk.decode() if isinstance(chunk, bytes) else str(chunk))

    body = "".join(events)
    assert '"type": "token"' in body
    assert '"type": "final"' in body
    assert body.index('"type": "token"') < body.index('"type": "final"')
    assert body.rstrip().endswith("data: [DONE]")


@pytest.mark.asyncio
async def test_chat_stream_returns_error_event_when_brain_fails(monkeypatch):
    monkeypatch.setattr(chat_routes, "_preflight", AsyncMock(return_value=None))

    class BrokenBrain:
        async def process(self, *args, **kwargs):
            raise RuntimeError("provider_unavailable")

    monkeypatch.setattr("app.twin_brain.unified_brain.unified_brain", BrokenBrain())
    response = await chat_routes.chat_stream(
        chat_routes.ChatRequest(message="Continue."),
        user_id="owner-a",
        tier="free",
    )

    events = []
    async for chunk in response.body_iterator:
        events.append(chunk.decode() if isinstance(chunk, bytes) else str(chunk))
    body = "".join(events)

    assert '"type": "error"' in body
    assert '"code": "streaming_unavailable"' in body
    assert body.rstrip().endswith("data: [DONE]")
