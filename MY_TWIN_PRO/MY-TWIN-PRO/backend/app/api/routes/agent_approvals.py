"""Authenticated approval inbox and resolution endpoints."""
from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies.auth import get_current_user_id, get_user_tier
from app.features.tools.approval_service import approval_service, ApprovalStoreUnavailable
from app.features.tools.execution_gateway import execution_gateway
from app.features.tools.tool_executor import tool_executor

router = APIRouter(prefix="/api/agent/approvals", tags=["agent-approvals"])


@router.get("")
async def list_pending_approvals(user_id: str = Depends(get_current_user_id)):
    try:
        return {"approvals": await approval_service.list_pending(user_id)}
    except ApprovalStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="approval_store_unavailable") from exc


@router.post("/{approval_id}/approve")
async def approve_action(
    approval_id: str,
    user_id: str = Depends(get_current_user_id),
    tier: str = Depends(get_user_tier),
):
    try:
        approved = await approval_service.approve(approval_id, user_id)
    except ApprovalStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="approval_store_unavailable") from exc
    if not approved:
        raise HTTPException(status_code=409, detail="approval_not_pending_or_expired")

    try:
        result = await execution_gateway.resume(
            approval_id=approval_id,
            user_id=user_id,
            tier=tier,
            executor=tool_executor._execute_registered,
        )
    except ApprovalStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="approval_store_unavailable") from exc
    if result.get("status") in {"failed", "denied"}:
        raise HTTPException(status_code=409, detail=result)
    return result


@router.post("/{approval_id}/deny")
async def deny_action(approval_id: str, user_id: str = Depends(get_current_user_id)):
    try:
        denied = await approval_service.deny(approval_id, user_id)
    except ApprovalStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="approval_store_unavailable") from exc
    if not denied:
        raise HTTPException(status_code=409, detail="approval_not_pending_or_expired")
    return {"status": "denied", "approval_id": approval_id}
