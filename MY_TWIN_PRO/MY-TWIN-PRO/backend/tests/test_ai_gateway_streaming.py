import pytest

from app.infrastructure.ai.ai_gateway import ai_gateway


@pytest.mark.asyncio
async def test_ai_gateway_streams_tokens_and_falls_back_before_first_token(monkeypatch):
    entries = [
        {"provider": "groq", "model": "groq-model"},
        {"provider": "openrouter", "model": "openrouter-model"},
    ]
    monkeypatch.setattr(ai_gateway, "_task_entries", lambda _task: entries)
    monkeypatch.setattr(
        ai_gateway.key_manager,
        "get_key",
        lambda provider: None if provider == "groq" else "openrouter-test-key",
    )
    monkeypatch.setattr(ai_gateway.key_manager, "mark_success", lambda *_args: None)
    monkeypatch.setattr(ai_gateway.key_manager, "mark_failure", lambda *_args: None)

    async def fake_stream(provider, model, prompt, key):
        assert provider == "openrouter"
        assert model == "openrouter-model"
        assert key == "openrouter-test-key"
        yield "first "
        yield "second"

    monkeypatch.setattr(ai_gateway, "_stream_oai", fake_stream)
    tokens = [
        token async for token in ai_gateway.stream(
            prompt="safe test prompt",
            task="general",
            user_id="owner",
            tier="free",
        )
    ]
    assert tokens == ["first ", "second"]


@pytest.mark.asyncio
async def test_ai_gateway_does_not_switch_provider_after_partial_stream(monkeypatch):
    entries = [
        {"provider": "groq", "model": "groq-model"},
        {"provider": "openrouter", "model": "openrouter-model"},
    ]
    monkeypatch.setattr(ai_gateway, "_task_entries", lambda _task: entries)
    monkeypatch.setattr(ai_gateway.key_manager, "get_key", lambda _provider: "test-key")
    monkeypatch.setattr(ai_gateway.key_manager, "mark_success", lambda *_args: None)
    monkeypatch.setattr(ai_gateway.key_manager, "mark_failure", lambda *_args: None)
    attempted = []

    async def broken_stream(provider, model, prompt, key):
        attempted.append(provider)
        yield "partial"
        raise RuntimeError("connection_lost")

    monkeypatch.setattr(ai_gateway, "_stream_oai", broken_stream)
    generator = ai_gateway.stream("safe prompt", task="general")
    assert await generator.__anext__() == "partial"
    with pytest.raises(RuntimeError, match="stream_interrupted"):
        await generator.__anext__()
    assert attempted == ["groq"]


@pytest.mark.asyncio
async def test_ai_gateway_never_fakes_streaming_for_non_streaming_providers(monkeypatch):
    monkeypatch.setattr(
        ai_gateway,
        "_task_entries",
        lambda _task: [{"provider": "huggingface", "model": "hf-model"}],
    )
    generator = ai_gateway.stream("safe prompt", task="general")
    with pytest.raises(RuntimeError, match="streaming_provider_unavailable"):
        await generator.__anext__()
