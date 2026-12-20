from types import SimpleNamespace

import pytest

from app.twin_state.preventive_scheduler import PreventiveScheduler


class FakeQuery:
    def __init__(self):
        self.selected = None
        self.limit_value = None

    def select(self, columns):
        self.selected = columns
        return self

    def limit(self, value):
        self.limit_value = value
        return self

    def execute(self):
        return SimpleNamespace(data=[{"id": "user-1"}])


class FakeDatabase:
    def __init__(self):
        self.table_name = None
        self.query = FakeQuery()

    def table(self, name):
        self.table_name = name
        return self.query


@pytest.mark.asyncio
async def test_preventive_scheduler_uses_canonical_database_client(monkeypatch):
    from app.infrastructure.database import supabase_client

    database = FakeDatabase()
    monkeypatch.setattr(supabase_client, "get_db", lambda: database)

    async def no_intervention(*_args, **_kwargs):
        return {"should_intervene": False}

    from app.features.life_coach.preventive_coach import preventive_coach
    monkeypatch.setattr(preventive_coach, "check_and_intervene", no_intervention)

    await PreventiveScheduler()._check_all_active_users()

    assert database.table_name == "profiles"
    assert database.query.selected == "id"
    assert database.query.limit_value == 50
