from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.infrastructure.database import supabase_client
from app.twin_state import preventive_scheduler as scheduler_module


class Query:
    def __init__(self, data):
        self.data = data
    def select(self, *_args): return self
    def eq(self, *_args): return self
    def is_(self, *_args): return self
    def gte(self, *_args): return self
    def order(self, *_args, **_kwargs): return self
    def limit(self, *_args): return self
    def execute(self): return SimpleNamespace(data=self.data)


class FakeDatabase:
    def __init__(self, profile, state, recent=None):
        self.profile, self.state, self.recent = profile, state, recent or []
    def table(self, name):
        if name == "profiles": return Query([self.profile])
        if name == "twin_internal_states": return Query([self.state])
        if name == "proactive_notifications": return Query(self.recent)
        raise AssertionError(name)


@pytest.mark.asyncio
async def test_preventive_scheduler_uses_fresh_state_and_explicit_opt_in(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    profile = {"id": "user-1", "lang": "en", "push_token": "ExponentPushToken[test]",
               "push_settings": {"enabled": True, "proactive_enabled": True}}
    state = {"mood": "sad", "energy_level": 0.2, "updated_at": now}
    db = FakeDatabase(profile, state)
    monkeypatch.setattr(supabase_client, "get_db", lambda: db)
    coach = Mock(return_value={"should_intervene": True, "intervention_level": "medium",
                               "intervention_message": "I wanted to check on you."})
    monkeypatch.setattr(scheduler_module.preventive_coach, "check_and_intervene", coach)
    from app.features.life_coach import proactive_notifications as notifications_module
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(notifications_module.proactive_notifications, "send_proactive_message", send)

    await scheduler_module.PreventiveScheduler()._check_all_active_users()

    current_state = coach.call_args.args[1]
    assert current_state["energy"] == 20
    assert current_state["mood_valence"] == 0.2
    assert coach.call_args.args[3] == "en"
    send.assert_awaited_once()
    assert send.call_args.args[0:2] == ("user-1", "I wanted to check on you.")
    assert send.call_args.kwargs["lang"] == "en"


@pytest.mark.asyncio
async def test_preventive_scheduler_skips_users_without_proactive_consent(monkeypatch):
    profile = {"id": "user-2", "lang": "ar", "push_token": "ExponentPushToken[test]",
               "push_settings": {"enabled": True, "proactive_enabled": False}}
    state = {"mood": "sad", "energy_level": 0.1, "updated_at": datetime.now(timezone.utc).isoformat()}
    db = FakeDatabase(profile, state)
    monkeypatch.setattr(supabase_client, "get_db", lambda: db)
    coach = Mock()
    monkeypatch.setattr(scheduler_module.preventive_coach, "check_and_intervene", coach)
    from app.features.life_coach import proactive_notifications as notifications_module
    send = AsyncMock()
    monkeypatch.setattr(notifications_module.proactive_notifications, "send_proactive_message", send)

    await scheduler_module.PreventiveScheduler()._check_all_active_users()

    coach.assert_not_called()
    send.assert_not_awaited()


def test_preventive_scheduler_is_managed_by_api_lifespan():
    from pathlib import Path

    backend_main = Path(__file__).resolve().parents[1] / "main.py"
    source = backend_main.read_text(encoding="utf-8")
    assert "asyncio.create_task(" in source
    assert "preventive_scheduler.start()" in source
    assert "preventive_scheduler_instance.stop()" in source
    assert "preventive_scheduler_task.cancel()" in source
