"""Mandatory policy and approval gate before tool side effects."""
import logging
import hashlib
import hmac
import json
from typing import Any, Awaitable, Callable, Dict

from app.features.tools.execution_policy import execution_policy
from app.features.tools.approval_service import approval_service, ApprovalStoreUnavailable

logger = logging.getLogger("execution_gateway")
ToolExecutorCallback = Callable[..., Awaitable[Any]]


class ExecutionGateway:
    async def execute(
        self, tool_name: str, message: str, user_id: str, tier: str,
        executor: ToolExecutorCallback,
    ) -> Any:
        from app.features.tools.tool_registry import ToolRegistry

        if not user_id or not isinstance(message, str) or len(message) > 12000:
            return {"status": "denied", "reason": "invalid_execution_context"}
        metadata = ToolRegistry.get_metadata(tool_name)
        from app.engine.constitution.constitution_engine import constitution_engine
        constitutional = constitution_engine.check_tool_execution(tool_name, metadata)
        if not constitutional["allowed"]:
            return {"status": "denied", "reason": constitutional["reason"]}
        decision = execution_policy.evaluate(tool_name, metadata, tier)
        if decision["decision"] == "deny":
            return {"status": "denied", "reason": decision["reason"]}
        if decision["decision"] == "require_approval":
            summary = f"{metadata.get('description', tool_name)}: {message[:160]}"
            try:
                record = await approval_service.create(
                    user_id=user_id,
                    tool_name=tool_name,
                    risk_level=decision["risk_level"],
                    summary=summary,
                    payload={"message": message, "tier": tier},
                )
            except Exception as exc:
                logger.warning("Sensitive action blocked because approval persistence failed (%s)", type(exc).__name__)
                return {"status": "blocked", "reason": "approval_store_unavailable"}
            return {
                "status": "approval_required",
                "approval_id": record["id"],
                "summary": record["summary"],
                "expires_at": record["expires_at"],
            }
        return await executor(tool_name=tool_name, message=message, user_id=user_id, tier=tier)

    async def resume(
        self, approval_id: str, user_id: str, tier: str, executor: ToolExecutorCallback,
    ) -> Dict[str, Any]:
        record = await approval_service.get(approval_id, user_id)
        if not record:
            return {"status": "not_found"}
        if record.get("status") == "pending":
            return {"status": "approval_pending"}
        if record.get("status") != "approved":
            return {"status": record.get("status", "not_executable")}

        from datetime import datetime, timezone
        expires_at = datetime.fromisoformat(record["expires_at"].replace("Z", "+00:00"))
        if expires_at <= datetime.now(timezone.utc):
            await approval_service.expire(approval_id, user_id)
            return {"status": "expired"}

        claimed = await approval_service.claim(approval_id, user_id)
        if not claimed:
            return {"status": "already_claimed_or_resolved"}

        payload = claimed.get("payload")
        tool_name = str(claimed.get("tool_name") or "")
        if not isinstance(payload, dict) or not tool_name:
            await approval_service.fail(approval_id, user_id, "approval_payload_invalid")
            return {"status": "denied", "reason": "approval_payload_invalid"}

        normalized_payload = {
            "message": str(payload.get("message", ""))[:12000],
            "tier": str(payload.get("tier", "free")),
        }
        encoded_payload = json.dumps(normalized_payload, ensure_ascii=False, sort_keys=True)
        actual_hash = hashlib.sha256(encoded_payload.encode("utf-8")).hexdigest()
        expected_hash = claimed.get("payload_hash")
        if not isinstance(expected_hash, str) or not hmac.compare_digest(expected_hash, actual_hash):
            await approval_service.fail(approval_id, user_id, "approval_payload_integrity_failed")
            return {"status": "denied", "reason": "approval_payload_integrity_failed"}

        tier = str(tier or "free")
        message = normalized_payload["message"]

        from app.features.tools.tool_registry import ToolRegistry
        metadata = ToolRegistry.get_metadata(tool_name)
        from app.engine.constitution.constitution_engine import constitution_engine
        constitutional = constitution_engine.check_tool_execution(tool_name, metadata)
        if not constitutional["allowed"]:
            await approval_service.fail(approval_id, user_id, constitutional["reason"])
            return {"status": "denied", "reason": constitutional["reason"]}
        decision = execution_policy.evaluate(tool_name, metadata, tier)
        if decision["decision"] == "deny":
            await approval_service.fail(approval_id, user_id, decision["reason"])
            return {"status": "denied", "reason": decision["reason"]}

        try:
            result = await executor(
                tool_name=tool_name, message=message, user_id=user_id, tier=tier,
            )
            if result is None:
                await approval_service.fail(approval_id, user_id, "tool_execution_failed")
                return {"status": "failed", "reason": "tool_execution_failed"}
            summary = str(result) if not isinstance(result, dict) else str(result.get("status", "completed"))
            if not await approval_service.complete(approval_id, user_id, summary):
                return {"status": "executed_audit_pending", "result": result}
            return {"status": "executed", "result": result}
        except Exception as exc:
            await approval_service.fail(approval_id, user_id, type(exc).__name__)
            logger.warning("Approved tool execution failed (%s)", type(exc).__name__)
            return {"status": "failed", "reason": "tool_execution_failed"}


execution_gateway = ExecutionGateway()
