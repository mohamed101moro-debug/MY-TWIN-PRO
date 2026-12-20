import logging

import pytest

from main import unhandled


@pytest.mark.asyncio
async def test_unhandled_error_does_not_log_exception_message(caplog):
    secret_marker = "SYNTHETIC_SECRET_CANARY_DO_NOT_LOG"

    with caplog.at_level(logging.ERROR, logger="mytwin.api"):
        response = await unhandled(None, RuntimeError(secret_marker))

    assert response.status_code == 500
    assert secret_marker not in response.body.decode("utf-8")
    assert secret_marker not in caplog.text
    assert "unhandled request failure (RuntimeError)" in caplog.text
