"""Tool execution adapter; all calls pass through the mandatory Execution Gateway."""
import asyncio
import hashlib
import inspect
import logging
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger("tool_executor")
_cache: Dict[str, Dict[str, Any]] = {}
CACHE_TTL_SECONDS = 300


class ToolExecutor:
    async def execute(
        self, tool_name: str, message: str, user_id: str, tier: str = "free",
        user_profile: Optional[Dict] = None,
    ) -> Any:
        from app.features.tools.execution_gateway import execution_gateway
        return await execution_gateway.execute(
            tool_name=tool_name,
            message=message,
            user_id=user_id,
            tier=tier,
            executor=self._execute_registered,
        )

    async def _execute_registered(
        self, tool_name: str, message: str, user_id: str, tier: str = "free",
    ) -> Optional[str]:
        from app.features.tools.capability_registry import CapabilityRegistry
        from app.features.tools.tool_registry import ToolRegistry

        tool_func = CapabilityRegistry.get(tool_name) or ToolRegistry.get_tool(tool_name)
        if not tool_func:
            logger.warning("Registered tool function not found: %s", tool_name)
            return None

        cache_material = "\0".join((user_id, tool_name, tier, message))
        cache_key = hashlib.sha256(cache_material.encode("utf-8")).hexdigest()
        cached = _cache.get(cache_key)
        if cached and time.monotonic() - cached["time"] < CACHE_TTL_SECONDS:
            return cached["result"]

        started = time.monotonic()
        try:
            value = tool_func(user_id, message)
            result = await asyncio.wait_for(value, timeout=15.0) if inspect.isawaitable(value) else value
            if result is None:
                CapabilityRegistry.update_health(tool_name, (time.monotonic() - started) * 1000, False)
                return None
            _cache[cache_key] = {"result": result, "time": time.monotonic()}
            await self._save_to_history(user_id, tool_name, str(result)[:500])
            elapsed = (time.monotonic() - started) * 1000
            CapabilityRegistry.update_health(tool_name, elapsed, True)
            logger.info("Tool %s completed in %.0fms", tool_name, elapsed)
            return result
        except asyncio.TimeoutError:
            CapabilityRegistry.update_health(tool_name, 15000, False)
            logger.warning("Tool %s timed out", tool_name)
            return None
        except Exception as exc:
            CapabilityRegistry.update_health(tool_name, (time.monotonic() - started) * 1000, False)
            logger.error("Tool %s failed (%s)", tool_name, type(exc).__name__)
            return None

    async def execute_pipeline(
        self, capabilities: List[str], message: str, user_id: str, tier: str = "free",
    ) -> List[Dict[str, Any]]:
        results = []
        for capability in capabilities:
            result = await self.execute(capability, message, user_id, tier)
            approval_required = isinstance(result, dict) and result.get("status") == "approval_required"
            results.append({
                "capability": capability,
                "result": result,
                "success": result is not None and not approval_required,
                "approval_required": approval_required,
            })
            if approval_required:
                break
        return results

    async def _save_to_history(self, user_id: str, tool_name: str, result: str) -> None:
        try:
            from datetime import datetime, timezone
            from app.infrastructure.database.supabase_client import get_db
            db = get_db()
            if db:
                db.table("projects").insert({
                    "title": f"أداة: {tool_name}",
                    "type": "tool",
                    "data": {"tool": tool_name, "result": result[:500]},
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "user_id": user_id,
                }).execute()
        except Exception as exc:
            logger.debug("Tool history write skipped (%s)", type(exc).__name__)


tool_executor = ToolExecutor()
