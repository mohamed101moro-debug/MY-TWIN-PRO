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


@router.get("/{approval_id}")
async def get_approval_status(
    approval_id: str,
    user_id: str = Depends(get_current_user_id),
):
    try:
        record = await approval_service.get(approval_id, user_id)
    except ApprovalStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="approval_store_unavailable") from exc
    if not record:
        raise HTTPException(status_code=404, detail="approval_not_found")
    # Never expose the stored execution payload, payload hash, or idempotency key.
    return {
        key: record.get(key)
        for key in (
            "id", "tool_name", "risk_level", "summary", "status",
            "created_at", "expires_at", "resolved_at", "executed_at",
            "result_summary", "error_code",
        )
    }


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
    if result.get("status") == "executed":
        from app.features.tools.task_runtime import task_runtime
        await task_runtime.resolve_approval(
            user_id, approval_id, True, output=result.get("result"),
        )
    elif result.get("status") in {"failed", "denied", "not_found", "expired"}:
        from app.features.tools.task_runtime import task_runtime
        await task_runtime.resolve_approval(
            user_id, approval_id, False, output=result,
            error_code=str(result.get("reason") or result.get("status") or "approval_failed"),
        )
        raise HTTPException(status_code=409, detail=result)
    elif result.get("status") == "executed_audit_pending":
        from app.features.tools.task_runtime import task_runtime
        await task_runtime.resolve_approval(
            user_id, approval_id, False, output={"status": "executed_audit_pending"},
            error_code="approval_audit_pending_no_retry",
        )
        raise HTTPException(status_code=503, detail=result)
    return result


@router.post("/{approval_id}/deny")
async def deny_action(approval_id: str, user_id: str = Depends(get_current_user_id)):
    try:
        denied = await approval_service.deny(approval_id, user_id)
    except ApprovalStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="approval_store_unavailable") from exc
    if not denied:
        raise HTTPException(status_code=409, detail="approval_not_pending_or_expired")
    from app.features.tools.task_runtime import task_runtime
    await task_runtime.resolve_approval(
        user_id, approval_id, False,
        output={"status": "denied"}, error_code="approval_denied",
    )
    return {"status": "denied", "approval_id": approval_id}
