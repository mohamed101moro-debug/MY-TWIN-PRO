import pytest

from app.twin_state import relationship_service as service


class Query:
    def __init__(self, rows):
        self.rows = rows
        self.filters = {}
    def select(self, *_args, **_kwargs): return self
    def eq(self, key, value):
        self.filters[key] = value
        return self
    def order(self, *_args, **_kwargs): return self
    def limit(self, *_args, **_kwargs): return self
    def execute(self):
        rows = [row for row in self.rows if all(row.get(k) == v for k, v in self.filters.items())]
        return type("Result", (), {"data": rows})()


class DB:
    def __init__(self, rows):
        self.rows = rows
    def table(self, _name):
        return Query(self.rows)


@pytest.mark.asyncio
async def test_empty_relationship_starts_as_stranger(monkeypatch):
    monkeypatch.setattr(service, "DB_AVAILABLE", True)
    monkeypatch.setattr(service, "get_db", lambda: DB([]))

    state = await service.load("owner-a")

    assert state["stage"] == "stranger"
    assert state["bond_level"] == 0
    assert state["trust"] == 0


@pytest.mark.asyncio
async def test_latest_relationship_snapshot_determines_stage(monkeypatch):
    monkeypatch.setattr(service, "DB_AVAILABLE", True)
    monkeypatch.setattr(service, "get_db", lambda: DB([{
        "user_id": "owner-a", "trust": 83, "openness": 70, "attachment": 65, "comfort": 80,
        "stage": "trusted_companion",
    }]))

    state = await service.load("owner-a")

    assert state["stage"] == "trusted_companion"
    assert state["bond_level"] == 83


@pytest.mark.asyncio
async def test_update_advances_stage_and_persists_snapshot(monkeypatch):
    monkeypatch.setattr(service, "DB_AVAILABLE", True)
    monkeypatch.setattr(service, "get_db", lambda: DB([{
        "user_id": "owner-a", "trust": 39, "openness": 40, "attachment": 30, "comfort": 40,
        "stage": "familiar",
    }]))
    captured = {}

    async def store_snapshot(user_id, dimensions, stage):
        captured.update(user_id=user_id, dimensions=dimensions, stage=stage)
        return "snapshot-id"

    monkeypatch.setattr(service, "TCMA_RELATIONSHIP_AVAILABLE", True)
    monkeypatch.setattr(service, "store_relationship_snapshot", store_snapshot)

    state = await service.update(
        "owner-a",
        emotion={"primary": "joy", "intensity": 1.0},
        message="good news",
    )

    assert state["trust"] == 41
    assert state["stage"] == "friend"
    assert captured["stage"] == "friend"
    assert captured["user_id"] == "owner-a"


@pytest.mark.asyncio
async def test_relationship_database_failure_does_not_invent_default(monkeypatch):
    monkeypatch.setattr(service, "DB_AVAILABLE", True)
    def unavailable():
        raise RuntimeError("database unavailable")
    monkeypatch.setattr(service, "get_db", unavailable)

    with pytest.raises(RuntimeError, match="relationship_state_unavailable"):
        await service.load("owner-a")


@pytest.mark.asyncio
async def test_relationship_snapshot_read_is_owner_scoped(monkeypatch):
    monkeypatch.setattr(service, "DB_AVAILABLE", True)
    monkeypatch.setattr(service, "get_db", lambda: DB([
        {"user_id": "owner-a", "trust": 17, "openness": 10, "attachment": 5, "comfort": 8, "stage": "stranger"},
        {"user_id": "owner-b", "trust": 98, "openness": 99, "attachment": 99, "comfort": 99, "relationship_stage": "soul_twin"},
    ]))

    state = await service.load("owner-a")

    assert state["bond_level"] == 17
    assert state["stage"] == "stranger"
