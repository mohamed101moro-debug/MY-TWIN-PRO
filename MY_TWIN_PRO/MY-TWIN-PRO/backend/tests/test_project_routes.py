from types import SimpleNamespace

import pytest

from app.api.routes import projects


class FakeQuery:
    def __init__(self, rows=None):
        self.rows = rows if rows is not None else []
        self.filters = []
        self.inserted = None

    def select(self, *_args, **_kwargs):
        return self

    def insert(self, payload):
        self.inserted = payload
        self.rows = [{**payload, "id": "project-created"}]
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, *_args, **_kwargs):
        return self

    def execute(self):
        return SimpleNamespace(data=self.rows)


class FakeDatabase:
    def __init__(self, rows=None):
        self.query = FakeQuery(rows)

    def table(self, _name):
        return self.query


@pytest.mark.asyncio
async def test_project_create_uses_authenticated_owner_not_client_identity(monkeypatch):
    from app.infrastructure.database import supabase_client

    database = FakeDatabase()
    monkeypatch.setattr(supabase_client, "get_supabase_client", lambda: database)
    request = projects.ProjectCreate(
        type="study",
        title="My project",
        preview="A saved project",
        data={"notes": "hello"},
        tags=["learning"],
        pinned=False,
    )

    result = await projects.create_project(request, user_id="authenticated-owner")

    assert result["project"]["user_id"] == "authenticated-owner"
    assert database.query.inserted["user_id"] == "authenticated-owner"


@pytest.mark.asyncio
async def test_project_read_is_scoped_to_authenticated_owner(monkeypatch):
    from app.infrastructure.database import supabase_client

    database = FakeDatabase([{"id": "project-1", "user_id": "authenticated-owner"}])
    monkeypatch.setattr(supabase_client, "get_supabase_client", lambda: database)

    result = await projects.get_project("project-1", user_id="authenticated-owner")

    assert result["project"]["id"] == "project-1"
    assert ("id", "project-1") in database.query.filters
    assert ("user_id", "authenticated-owner") in database.query.filters


@pytest.mark.asyncio
async def test_project_read_does_not_expose_another_users_project(monkeypatch):
    from app.infrastructure.database import supabase_client
    from fastapi import HTTPException

    database = FakeDatabase([])
    monkeypatch.setattr(supabase_client, "get_supabase_client", lambda: database)

    with pytest.raises(HTTPException) as error:
        await projects.get_project("foreign-project", user_id="authenticated-owner")

    assert error.value.status_code == 404
    assert ("user_id", "authenticated-owner") in database.query.filters
