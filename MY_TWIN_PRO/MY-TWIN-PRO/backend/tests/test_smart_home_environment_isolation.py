import pytest

from app.features.smart_home.environment_engine import EnvironmentEngine


@pytest.mark.asyncio
async def test_environment_world_model_is_per_request_and_not_shared(monkeypatch):
    engine = EnvironmentEngine()

    async def discover(user_id):
        return [{
            "entity_id": f"light.{user_id}",
            "name": user_id,
            "domain": "light",
            "area_id": "office",
            "state": "on",
        }]

    async def no_weather(*_args):
        return {}

    async def no_people(*_args):
        return []

    monkeypatch.setattr("app.features.smart_home.device_controllers.discover_devices", discover)
    monkeypatch.setattr(engine, "_get_weather", no_weather)
    monkeypatch.setattr(engine, "_get_people", no_people)

    owner_a = await engine.build_world_model("owner-a")
    owner_b = await engine.build_world_model("owner-b")

    assert owner_a["rooms"]["office"]["devices"][0]["entity_id"] == "light.owner-a"
    assert owner_b["rooms"]["office"]["devices"][0]["entity_id"] == "light.owner-b"
    assert not hasattr(engine, "world_model")
