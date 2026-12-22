"""Alert delivery must fail closed and never report false success."""
import httpx
import pytest

from app.observability import alert_service


@pytest.mark.asyncio
async def test_alert_without_any_destination_returns_false(monkeypatch):
    for name in (
        "SLACK_WEBHOOK_URL",
        "TELEGRAM_ALERT_CHAT_ID",
        "TELEGRAM_BOT_TOKEN",
        "DISCORD_WEBHOOK_URL",
    ):
        monkeypatch.delenv(name, raising=False)

    assert await alert_service.send_alert("synthetic test") is False


@pytest.mark.asyncio
async def test_telegram_non_2xx_is_not_reported_as_delivered(monkeypatch, caplog):
    token = "test-secret-token-never-log"
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", token)
    monkeypatch.setenv("TELEGRAM_ALERT_CHAT_ID", "synthetic-chat")
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)

    class Response:
        status_code = 503

        def raise_for_status(self):
            request = httpx.Request("POST", f"https://api.telegram.org/bot{token}/sendMessage")
            response = httpx.Response(503, request=request)
            raise httpx.HTTPStatusError("provider rejected request", request=request, response=response)

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def post(self, *_args, **_kwargs):
            return Response()

    monkeypatch.setattr(alert_service.httpx, "AsyncClient", Client)

    assert await alert_service.send_alert("synthetic alert") is False
    assert token not in caplog.text


@pytest.mark.asyncio
async def test_telegram_2xx_is_reported_as_delivered(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_ALERT_CHAT_ID", "synthetic-chat")
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)

    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def post(self, *_args, **_kwargs):
            return Response()

    monkeypatch.setattr(alert_service.httpx, "AsyncClient", Client)

    assert await alert_service.send_alert("synthetic alert") is True
