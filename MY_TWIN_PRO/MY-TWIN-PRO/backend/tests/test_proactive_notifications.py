from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.features.life_coach.proactive_notifications import ProactiveNotifications
from app.infrastructure.database import supabase_client
from app.infrastructure.push import expo_push


class Query:
    def __init__(self, data):
        self.data = data
        self.inserted = None
    def select(self, *_args): return self
    def eq(self, *_args): return self
    def limit(self, *_args): return self
    def insert(self, payload): self.inserted = payload; return self
    def execute(self): return SimpleNamespace(data=self.data)


class FakeDatabase:
    def __init__(self, profile):
        self.profile = profile
        self.history = None
    def table(self, name):
        if name == "profiles": return Query([self.profile])
        if name == "proactive_notifications":
            self.history = Query([])
            return self.history
        raise AssertionError(name)


@pytest.mark.asyncio
async def test_proactive_notification_fails_closed_without_both_opt_ins(monkeypatch):
    db = FakeDatabase({"push_token": "ExponentPushToken[test]",
                       "push_settings": {"enabled": True, "proactive_enabled": False}})
    monkeypatch.setattr(supabase_client, "get_db", lambda: db)
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(expo_push, "send_push", send)

    result = await ProactiveNotifications().send_proactive_message("user-1", "hello")

    assert result is False
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_proactive_notification_uses_expo_and_records_success(monkeypatch):
    db = FakeDatabase({"push_token": "ExponentPushToken[test]",
                       "push_settings": {"enabled": True, "proactive_enabled": True}})
    monkeypatch.setattr(supabase_client, "get_db", lambda: db)
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(expo_push, "send_push", send)

    result = await ProactiveNotifications().send_proactive_message(
        "user-1", "hello", {"feature": "preventive_coach"}, lang="en"
    )

    assert result is True
    send.assert_awaited_once()
    assert db.history.inserted["user_id"] == "user-1"
    assert db.history.inserted["body"] == "hello"
