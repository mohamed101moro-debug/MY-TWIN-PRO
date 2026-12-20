from datetime import datetime, timezone, timedelta
from types import SimpleNamespace

import pytest


class FakeQuery:
    def __init__(self, db, table):
        self.db = db
        self.table = table
        self.filters = []
        self.is_delete = False
        self.range_args = None

    def select(self, *_args, **_kwargs):
        return self

    def delete(self):
        self.is_delete = True
        return self

    def eq(self, key, value):
        self.filters.append(("eq", key, value))
        return self

    def lt(self, key, value):
        self.filters.append(("lt", key, value))
        return self

    def range(self, start, end):
        self.range_args = (start, end)
        return self

    def execute(self):
        if self.table == "profiles" and self.range_args:
            if self.range_args[0] == 0:
                return SimpleNamespace(data=[
                    {"id": "00000000-0000-4000-8000-000000000001", "tier": "free"},
                    {"id": "00000000-0000-4000-8000-000000000002", "tier": "pro"},
                ])
            return SimpleNamespace(data=[])

        if self.is_delete:
            self.db.deletes.append((self.table, list(self.filters)))
            return SimpleNamespace(data=[{"id": f"{self.table}-synthetic"}])

        return SimpleNamespace(data=[], count=0)


class FakeDB:
    def __init__(self):
        self.deletes = []

    def table(self, name):
        return FakeQuery(self, name)


@pytest.mark.asyncio
async def test_memory_cleanup_scopes_deletes_and_uses_each_users_tier(monkeypatch):
    from app.infrastructure.cache import memory_cleanup_service as cleanup

    db = FakeDB()
    monkeypatch.setattr(cleanup, "get_db", lambda: db)

    result = await cleanup.run_memory_cleanup()

    assert result["users_processed"] == 2
    assert len(db.deletes) == len(cleanup.TCMA_TABLES) * 2
    assert result["total_deleted"] == len(cleanup.TCMA_TABLES) * 2

    free_cutoff = None
    pro_cutoff = None
    for table, filters in db.deletes:
        owner_filters = [f for f in filters if f[0] == "eq" and f[1] == "user_id"]
        time_filters = [f for f in filters if f[0] == "lt"]
        assert len(owner_filters) == 1
        assert len(time_filters) == 1
        if owner_filters[0][2].endswith("0001"):
            free_cutoff = time_filters[0][2]
        elif owner_filters[0][2].endswith("0002"):
            pro_cutoff = time_filters[0][2]

    assert free_cutoff and pro_cutoff
    assert datetime.fromisoformat(free_cutoff) > datetime.fromisoformat(pro_cutoff)
    assert (datetime.fromisoformat(free_cutoff) - datetime.fromisoformat(pro_cutoff)).days >= 86


@pytest.mark.asyncio
async def test_memory_cleanup_dry_run_never_deletes(monkeypatch):
    from app.infrastructure.cache import memory_cleanup_service as cleanup

    db = FakeDB()
    monkeypatch.setattr(cleanup, "get_db", lambda: db)

    result = await cleanup.run_memory_cleanup(dry=True)

    assert result["dry_run"] is True
    assert db.deletes == []


@pytest.mark.asyncio
async def test_memory_repo_search_returns_memory_engine_results(monkeypatch):
    from app.infrastructure.database.memory_repo import memory_repo
    from app.memory.unified_memory import unified_memory_engine

    expected = [{"id": "memory-1", "content": "synthetic memory"}]
    retrieve = __import__("unittest.mock", fromlist=["AsyncMock"]).AsyncMock(
        return_value={"memories": expected, "count": 1}
    )
    monkeypatch.setattr(unified_memory_engine, "retrieve", retrieve)

    result = await memory_repo.search_memories("user-a", "synthetic", top_k=3)

    assert result == expected
    retrieve.assert_awaited_once_with("user-a", "synthetic", limit=3)


@pytest.mark.asyncio
async def test_memory_repo_cleanup_never_invokes_global_sweep(monkeypatch):
    from unittest.mock import AsyncMock
    from app.infrastructure.cache import memory_cleanup_service
    from app.infrastructure.database.memory_repo import memory_repo

    cleanup = AsyncMock(return_value={"total_deleted": 2})
    monkeypatch.setattr(memory_cleanup_service, "cleanup_user_memory", cleanup)

    result = await memory_repo.delete_old_memories("user-a", keep=20)

    assert result == 2
    cleanup.assert_awaited_once_with("user-a", dry=False)
