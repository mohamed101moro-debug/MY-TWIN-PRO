"""Secure Telegram account-linking API and webhook contracts."""
import hashlib
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import profile
from app.infrastructure.integrations import telegram_webhook
from app.infrastructure.database import supabase_client


class _InsertQuery:
    def __init__(self, captured):
        self.captured = captured

    def delete(self):
        return self

    def eq(self, *_args):
        return self

    def is_(self, *_args):
        return self

    def insert(self, payload):
        self.captured["insert"] = payload
        return self

    def select(self, *_args):
        return self

    def single(self):
        return self

    def execute(self):
        return SimpleNamespace(data={"id": "code-row", "expires_at": "2026-12-23T14:10:00+00:00"})


class _LinkCodeDB:
    def __init__(self):
        self.captured = {}

    def table(self, _name):
        return _InsertQuery(self.captured)


@pytest.mark.asyncio
async def test_authenticated_link_code_stores_only_sha256(monkeypatch):
    db = _LinkCodeDB()
    monkeypatch.setattr(profile, "get_service_role_db", lambda: db)

    result = await profile.create_telegram_link_code(user_id="11111111-1111-4111-8111-111111111111")

    code = result["code"]
    assert len(code) == 32
    assert result["telegram_command"] == f"/link {code}"
    assert result["expires_in_seconds"] == 600
    assert db.captured["insert"]["code_hash"] == hashlib.sha256(code.encode()).hexdigest()
    assert code not in str(db.captured["insert"])


def test_telegram_link_command_consumes_hashed_code_only_in_private_chat(monkeypatch):
    monkeypatch.setattr(telegram_webhook, "TELEGRAM_BOT_TOKEN", "test-bot-token")
    sender = AsyncMock(return_value=True)
    monkeypatch.setattr(telegram_webhook, "send_telegram_message", sender)
    captured = {}

    class RPCQuery:
        def execute(self):
            return SimpleNamespace(data="11111111-1111-4111-8111-111111111111")

    class DB:
        def rpc(self, name, args):
            captured["name"] = name
            captured["args"] = args
            return RPCQuery()

    monkeypatch.setattr(supabase_client, "get_service_role_db", lambda: DB())
    app = FastAPI()
    app.include_router(telegram_webhook.router)
    client = TestClient(app)
    code = "A" * 32

    response = client.post(
        telegram_webhook.TELEGRAM_WEBHOOK_PATH,
        headers={telegram_webhook.TELEGRAM_SECRET_HEADER: telegram_webhook._webhook_secret()},
        json={"message": {"text": f"/link {code}", "chat": {"id": 123456, "type": "private"}}},
    )

    assert response.status_code == 200
    assert captured["name"] == "consume_telegram_link_code"
    assert captured["args"] == {
        "p_code_hash": hashlib.sha256(code.encode()).hexdigest(),
        "p_chat_id": "123456",
    }
    assert "تم ربط حسابك بنجاح" in sender.await_args.args[1]


def test_telegram_link_command_rejects_group_chats_without_consuming_code(monkeypatch):
    monkeypatch.setattr(telegram_webhook, "TELEGRAM_BOT_TOKEN", "test-bot-token")
    sender = AsyncMock(return_value=True)
    monkeypatch.setattr(telegram_webhook, "send_telegram_message", sender)
    rpc_called = False

    def forbidden_rpc(*_args, **_kwargs):
        nonlocal rpc_called
        rpc_called = True
        raise AssertionError("group chat must not consume a link code")

    monkeypatch.setattr(supabase_client, "get_service_role_db", lambda: SimpleNamespace(rpc=forbidden_rpc))
    app = FastAPI()
    app.include_router(telegram_webhook.router)
    client = TestClient(app)

    response = client.post(
        telegram_webhook.TELEGRAM_WEBHOOK_PATH,
        headers={telegram_webhook.TELEGRAM_SECRET_HEADER: telegram_webhook._webhook_secret()},
        json={"message": {"text": "/link " + "B" * 32, "chat": {"id": -100123, "type": "group"}}},
    )

    assert response.status_code == 200
    assert rpc_called is False
    assert "محادثة خاصة" in sender.await_args.args[1]


def test_telegram_free_chat_uses_the_same_chat_route_as_mobile(monkeypatch):
    from app.api.dependencies import auth as auth_dependencies
    from app.api.routes import chat as chat_routes

    monkeypatch.setattr(telegram_webhook, "TELEGRAM_BOT_TOKEN", "test-bot-token")
    monkeypatch.setattr(
        telegram_webhook,
        "_find_user_by_telegram",
        AsyncMock(return_value="owner-a"),
    )
    monkeypatch.setattr(auth_dependencies, "get_user_tier", AsyncMock(return_value="free"))
    shared_chat = AsyncMock(return_value={"reply": "shared pipeline reply"})
    monkeypatch.setattr(chat_routes, "chat", shared_chat)
    sender = AsyncMock(return_value=True)
    monkeypatch.setattr(telegram_webhook, "send_telegram_message", sender)

    app = FastAPI()
    app.include_router(telegram_webhook.router)
    client = TestClient(app)
    response = client.post(
        telegram_webhook.TELEGRAM_WEBHOOK_PATH,
        headers={telegram_webhook.TELEGRAM_SECRET_HEADER: telegram_webhook._webhook_secret()},
        json={"message": {"text": "مرحبا", "chat": {"id": 123456, "type": "private"}}},
    )

    assert response.status_code == 200
    assert shared_chat.await_count == 1
    request = shared_chat.await_args.args[0]
    assert request.message == "مرحبا"
    assert shared_chat.await_args.kwargs == {"user_id": "owner-a", "tier": "free"}
    assert "shared pipeline reply" in sender.await_args.args[1]
