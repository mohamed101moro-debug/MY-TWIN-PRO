"""Telegram webhook registration, authentication and delivery contracts."""
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.infrastructure.integrations import telegram_webhook


@pytest.mark.asyncio
async def test_setup_webhook_normalizes_railway_domain_and_sets_secret(monkeypatch):
    monkeypatch.setattr(telegram_webhook, "TELEGRAM_BOT_TOKEN", "test-bot-token")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "my-twin-pro-production.up.railway.app")
    captured = {}

    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": True, "result": True}

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def post(self, url, json):
            captured["url"] = url
            captured["json"] = json
            return Response()

    monkeypatch.setattr(telegram_webhook.httpx, "AsyncClient", Client)

    assert await telegram_webhook.setup_webhook() is True
    assert captured["url"] == "https://api.telegram.org/bottest-bot-token/setWebhook"
    assert captured["json"]["url"] == "https://my-twin-pro-production.up.railway.app/api/telegram/webhook"
    assert captured["json"]["secret_token"] == telegram_webhook._webhook_secret()


def test_webhook_rejects_requests_without_telegram_secret(monkeypatch):
    monkeypatch.setattr(telegram_webhook, "TELEGRAM_BOT_TOKEN", "test-bot-token")
    app = FastAPI()
    app.include_router(telegram_webhook.router)
    client = TestClient(app)

    response = client.post(
        telegram_webhook.TELEGRAM_WEBHOOK_PATH,
        json={"message": {"text": "/start", "chat": {"id": 123}}},
    )

    assert response.status_code == 403


def test_start_message_is_processed_only_with_valid_telegram_secret(monkeypatch):
    monkeypatch.setattr(telegram_webhook, "TELEGRAM_BOT_TOKEN", "test-bot-token")
    monkeypatch.setattr(telegram_webhook, "_find_user_by_telegram", AsyncMock(return_value=None))
    sender = AsyncMock(return_value=True)
    monkeypatch.setattr(telegram_webhook, "send_telegram_message", sender)

    app = FastAPI()
    app.include_router(telegram_webhook.router)
    client = TestClient(app)
    response = client.post(
        telegram_webhook.TELEGRAM_WEBHOOK_PATH,
        headers={telegram_webhook.TELEGRAM_SECRET_HEADER: telegram_webhook._webhook_secret()},
        json={
            "message": {
                "text": "/start",
                "chat": {"id": 123},
                "from": {"first_name": "Test"},
            }
        },
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    sender.assert_awaited_once()
    assert "MyTwin" in sender.await_args.args[1]


def test_telegram_router_is_in_central_api_registry():
    from app.api.routes import api_router

    assert any(
        getattr(route, "path", None) == telegram_webhook.TELEGRAM_WEBHOOK_PATH
        for route in api_router.routes
    )


def test_unauthenticated_telegram_send_relay_is_not_exposed():
    paths = {getattr(route, "path", None) for route in telegram_webhook.router.routes}
    assert "/api/telegram/send" not in paths



def test_http_transport_logs_cannot_expose_telegram_bot_api_urls():
    import logging

    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
    assert logging.getLogger("httpcore").getEffectiveLevel() >= logging.WARNING
