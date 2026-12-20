import pytest

from app.twin_brain import unified_brain as brain_module


@pytest.mark.asyncio
async def test_unified_brain_stream_callback_and_persistence_run_once(monkeypatch):
    user_id = "authenticated-test-owner"
    calls = {"memory": 0, "relationship": 0, "experience": 0, "working": 0, "archive": 0, "world": 0}
    chunks = []

    async def identity(*_args):
        return {"identity": {"name": "MyTwin"}, "presentation": {"name": "MyTwin"},
                "bond_level": 10, "phase": "trusted", "personality_dna": {"empathy": 0.5}}

    async def dna(*_args):
        return {"curiosity": 0.5, "empathy": 0.5}

    async def save_dna(*_args):
        return None

    async def update_relationship(*_args, **_kwargs):
        calls["relationship"] += 1

    async def analyze_emotion(*_args, **_kwargs):
        return {"primary_emotion": "neutral", "real_emotion": "neutral", "intensity": 0.3}

    async def update_momentum(*_args, **_kwargs):
        return {"current_emotion": "neutral"}

    async def retrieve_memory(**_kwargs):
        return {"memories": [], "insights": []}

    async def get_engine_outputs(*_args, **_kwargs):
        return []

    async def store_memory(**_kwargs):
        calls["memory"] += 1

    async def fake_stream(**_kwargs):
        yield "Hello "
        yield "from "
        yield "MyTwin."

    async def capture_token(token):
        chunks.append(token)

    async def noop(*_args, **_kwargs):
        return None

    monkeypatch.setattr(brain_module, "get_usage_summary", lambda *_args: {"messages": {"remaining": 5}})
    monkeypatch.setattr(brain_module, "get_identity_context", identity)
    monkeypatch.setattr(brain_module, "get_personality_dna", dna)
    monkeypatch.setattr(brain_module, "save_personality_dna", save_dna)
    from app.twin_state import relationship_service
    async def load_relationship(*_args, **_kwargs):
        return {"bond_level": 10, "trust": 10, "stage": "trusted", "interaction_count": 1}
    monkeypatch.setattr(relationship_service, "load", load_relationship)
    monkeypatch.setattr(relationship_service, "update", update_relationship)
    monkeypatch.setattr(brain_module.unified_emotion_engine, "analyze", analyze_emotion)
    monkeypatch.setattr(brain_module.emotional_momentum_engine, "update_momentum", update_momentum)
    monkeypatch.setattr(brain_module.unified_memory_engine, "retrieve", retrieve_memory)
    monkeypatch.setattr(brain_module.unified_memory_engine, "get_engine_outputs", get_engine_outputs)
    monkeypatch.setattr(brain_module.unified_memory_engine, "store", store_memory)
    monkeypatch.setattr(brain_module, "build_response_stream", fake_stream)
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
        "relationship": 1,
        "experience": 1,
        "working": 1,
        "archive": 2,
        "world": 1,
    }
