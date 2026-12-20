"""Tool execution adapter; all calls pass through the mandatory Execution Gateway."""
import asyncio
import hashlib
import inspect
import logging
import json
import time
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("tool_executor")
_cache: Dict[str, Dict[str, Any]] = {}
CACHE_TTL_SECONDS = 300
MAX_CACHE_ENTRIES = 2048


def _cache_get(key: str) -> Tuple[bool, Any]:
    entry = _cache.get(key)
    if entry is None:
        return False, None
    if time.monotonic() - entry["time"] >= CACHE_TTL_SECONDS:
        _cache.pop(key, None)
        return False, None
    return True, entry["result"]


def _cache_set(key: str, result: Any) -> None:
    now = time.monotonic()
    expired = [
        cache_key for cache_key, entry in _cache.items()
        if now - entry["time"] >= CACHE_TTL_SECONDS
    ]
    for cache_key in expired:
        _cache.pop(cache_key, None)
    while len(_cache) >= MAX_CACHE_ENTRIES and key not in _cache:
        _cache.pop(next(iter(_cache)))
    _cache[key] = {"result": result, "time": now}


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

        # The tool registry is authoritative for side-effect classification.
        # Unknown tools default to non-cacheable: a cache hit must never skip an action.
        metadata = ToolRegistry.get_metadata(tool_name)
        if not metadata:
            metadata = CapabilityRegistry.get_metadata(tool_name)
        cacheable = metadata.get("side_effects") is False and metadata.get("cacheable", True) is True

        cache_material = "\0".join((user_id, tool_name, tier, message))
        cache_key = hashlib.sha256(cache_material.encode("utf-8")).hexdigest()
        if cacheable:
            found, cached_result = _cache_get(cache_key)
            if found:
                return cached_result

        started = time.monotonic()
        try:
            value = tool_func(user_id, message)
            timeout_seconds = 30.0 if tool_name == "device_control" else 15.0
            result = await asyncio.wait_for(value, timeout=timeout_seconds) if inspect.isawaitable(value) else value
            if result is None:
                CapabilityRegistry.update_health(tool_name, (time.monotonic() - started) * 1000, False)
                return None
            if cacheable:
                _cache_set(cache_key, result)
            try:
                await asyncio.wait_for(
                    self._save_to_history(user_id, tool_name, str(result)[:500]),
                    timeout=2.0,
                )
            except Exception as exc:
                logger.warning("Tool history persistence skipped (%s)", type(exc).__name__)
            elapsed = (time.monotonic() - started) * 1000
            CapabilityRegistry.update_health(tool_name, elapsed, True)
            logger.info("Tool %s completed in %.0fms", tool_name, elapsed)
            return result
        except asyncio.TimeoutError:
            CapabilityRegistry.update_health(tool_name, 30000 if tool_name == "device_control" else 15000, False)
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
        """Keep tool execution summaries in TCMA, never in the user's project list."""
        try:
            from app.memory.unified_memory import unified_memory_engine
            payload = {
                "tool": tool_name[:80],
                "result": result[:500],
                "source": "execution_gateway",
            }
            await unified_memory_engine.store_engine_output(
                user_id, "tool_execution", json.dumps(payload, ensure_ascii=False)
            )
        except Exception as exc:
            logger.warning("Tool execution memory write skipped (%s)", type(exc).__name__)


# Shared adapter instance used by API routes and the approval resume path.
tool_executor = ToolExecutor()
