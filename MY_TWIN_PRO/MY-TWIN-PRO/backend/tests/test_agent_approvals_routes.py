import pytest
from fastapi import HTTPException
from unittest.mock import AsyncMock

from app.api.routes import agent_approvals


@pytest.mark.asyncio
async def test_approval_status_is_owner_scoped_and_does_not_expose_payload(monkeypatch):
    record = {
        "id": "approval-a",
        "user_id": "owner-a",
        "tool_name": "device_control",
        "risk_level": "high",
        "summary": "Turn on office light",
        "status": "pending",
        "created_at": "2026-12-20T10:00:00+00:00",
        "expires_at": "2026-12-20T10:05:00+00:00",
        "payload": {"message": "sensitive device action payload"},
        "payload_hash": "private-hash",
        "idempotency_key": "private-idempotency",
    }
    get = AsyncMock(side_effect=lambda approval_id, user_id: record if user_id == "owner-a" else None)
    monkeypatch.setattr(agent_approvals.approval_service, "get", get)

    result = await agent_approvals.get_approval_status("approval-a", "owner-a")

    assert result["id"] == "approval-a"
    assert result["status"] == "pending"
    assert "payload" not in result
    assert "payload_hash" not in result
    assert "idempotency_key" not in result

    with pytest.raises(HTTPException) as error:
        await agent_approvals.get_approval_status("approval-a", "owner-b")
    assert error.value.status_code == 404
    assert get.await_args_list[-1].args == ("approval-a", "owner-b")


@pytest.mark.asyncio
async def test_approval_status_returns_503_when_store_is_unavailable(monkeypatch):
    from app.features.tools.approval_service import ApprovalStoreUnavailable

    monkeypatch.setattr(
        agent_approvals.approval_service,
        "get",
        AsyncMock(side_effect=ApprovalStoreUnavailable("db unavailable")),
    )
    with pytest.raises(HTTPException) as error:
        await agent_approvals.get_approval_status("approval-a", "owner-a")
    assert error.value.status_code == 503
