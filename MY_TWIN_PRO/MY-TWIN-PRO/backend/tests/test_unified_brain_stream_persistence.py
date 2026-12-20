import pytest

from app.twin_brain import unified_brain as brain_module


@pytest.mark.asyncio
async def test_unified_brain_stream_callback_and_persistence_run_once(monkeypatch):
    user_id = "authenticated-test-owner"
    calls = {"memory": 0, "experience": 0, "working": 0, "archive": 0, "world": 0}
    chunks = []

    monkeypatch.setattr(brain_module, "get_usage_summary", lambda *_args: {"messages": {"remaining": 5}})
    monkeypatch.setattr(brain_module, "get_identity_context", async lambda *_args: {
        "identity": {"name": "MyTwin"},
        "presentation": {"name": "MyTwin"},
    })
    monkeypatch.setattr(brain_module, "get_personality_dna", async lambda *_args: {
        "curiosity": 0.5, "empathy": 0.5,
    })
    monkeypatch.setattr(brain_module, "save_personality_dna", async lambda *_args: None)
    monkeypatch.setattr(brain_module, "load_relationship", async lambda *_args: {
        "bond_level": 10, "stage": "trusted",
    })
    monkeypatch.setattr(
        brain_module.unified_emotion_engine,
        "analyze",
        async lambda **_kwargs: {
            "primary_emotion": "neutral",
            "real_emotion": "neutral",
            "intensity": 0.3,
        },
    )
    monkeypatch.setattr(
        brain_module.emotional_momentum_engine,
        "update_momentum",
        async lambda **_kwargs: {"current_emotion": "neutral"},
    )
    monkeypatch.setattr(
        brain_module.unified_memory_engine,
        "retrieve",
        async lambda **_kwargs: {"memories": [], "insights": []},
    )
    monkeypatch.setattr(
        brain_module.unified_memory_engine,
        "get_engine_outputs",
        async lambda *_args, **_kwargs: [],
    )

    async def store_memory(**_kwargs):
        calls["memory"] += 1
    monkeypatch.setattr(brain_module.unified_memory_engine, "store", store_memory)

    async def fake_stream(**_kwargs):
        yield "Hello "
        yield "from "
        yield "MyTwin."
    monkeypatch.setattr(brain_module, "build_response_stream", fake_stream)

    async def capture_token(token):
        chunks.append(token)

    async def noop(*_args, **_kwargs):
        return None
    monkeypatch.setattr(brain_module.cognitive_load_engine, "evaluate_load", noop)
    monkeypatch.setattr(brain_module.salience_engine, "evaluate_salience", noop)

    from app.twin_state.experience_engine import experience_engine
    from app.twin_state.working_memory import working_memory
    from app.memory.archive import raw_archive
    from app.twin_state.world_model import world_model_engine

    async def experience(*_args, **_kwargs):
        calls["experience"] += 1
    async def working(*_args, **_kwargs):
        calls["working"] += 1
    async def archive(*_args, **_kwargs):
        calls["archive"] += 1
    async def world(*_args, **_kwargs):
        calls["world"] += 1

    monkeypatch.setattr(experience_engine, "process_event", experience)
    monkeypatch.setattr(working_memory, "add_interaction", working)
    monkeypatch.setattr(raw_archive, "archive_message", archive)
    monkeypatch.setattr(world_model_engine, "update_world", world)

    result = await brain_module.unified_brain.process(
        user_id,
        "A simple test message",
        tier="free",
        on_token=capture_token,
    )

    assert "".join(chunks) == "Hello from MyTwin."
    assert result["reply"] == "Hello from MyTwin."
    assert calls == {
        "memory": 1,
        "experience": 1,
        "working": 1,
        "archive": 2,
        "world": 1,
    }
