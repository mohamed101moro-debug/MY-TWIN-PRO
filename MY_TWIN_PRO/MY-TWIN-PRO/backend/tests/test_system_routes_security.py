from types import SimpleNamespace
import pytest

from app.api.routes import system_routes
from app.infrastructure.database import supabase_client


class Query:
    def __init__(self, calls):
        self.calls = calls

    def select(self, *_args):
        return self

    def eq(self, key, value):
        self.calls.append((key, value))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, *_args):
        return self

    def execute(self):
        return SimpleNamespace(data=[{"updated_at": "2026-12-20T00:00:00+00:00"}])


class Database:
    def __init__(self):
        self.calls = []

    def table(self, _name):
        return Query(self.calls)


@pytest.mark.asyncio
async def test_system_status_scopes_heartbeat_query_to_authenticated_user(monkeypatch):
    db = Database()
    monkeypatch.setattr(supabase_client, "get_db", lambda: db)

    result = await system_routes.system_status(user_id="owner-123")

    assert result["heartbeat_available"] is True
    assert ("user_id", "owner-123") in db.calls
    assert "heartbeat_error" not in result
