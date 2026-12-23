"""Bounded agent loop with tier-aware planning and approval interruption."""
import logging
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger("agent_loop")


class AgentLoop:
    def __init__(self, max_iterations: int = 5):
        self.max_iterations = max_iterations

    async def execute(
        self,
        plan: Dict[str, Any],
        user_id: str,
        message: str,
        emotion: Dict[str, Any],
        context_summary: str = "",
        lang: str = "ar",
        tier: str = "free",
    ) -> Dict[str, Any]:
        from app.features.tools.tool_registry import ToolRegistry
        from app.features.agent_budget import agent_budget
        from app.features.tools.tool_executor import tool_executor

        tool_results = []
        calls_made = 0
        cost_so_far = 0.0
        start_time = time.monotonic()
        tools_used = set()
        planned_tools = plan.get("allowed_tools") if isinstance(plan, dict) else None

        for iteration in range(1, self.max_iterations + 1):
            elapsed_ms = (time.monotonic() - start_time) * 1000
            all_tools = ToolRegistry.list_tools()
            available = [
                tool for tool in all_tools
                if tool not in tools_used and (not planned_tools or tool in planned_tools)
            ]
            if not available:
                break

            next_tool = await self._decide_next_action(
                message, available, emotion.get("primary", "neutral"), tier
            )
            if not next_tool or next_tool == "done":
                break

            if not await agent_budget.can_execute(
                next_tool, calls_made, cost_so_far, elapsed_ms, user_id, tier
            ):
                break

            tools_used.add(next_tool)
            calls_made += 1
            cost_so_far += agent_budget.get_tool_cost(next_tool)
            result = await tool_executor.execute(
                tool_name=next_tool, message=message, user_id=user_id, tier=tier,
            )

            if isinstance(result, dict) and result.get("status") == "approval_required":
                return {
                    "reply": "هذا الإجراء يحتاج موافقتك الصريحة قبل التنفيذ.",
                    "provider": "agent_loop",
                    "status": "approval_required",
                    "approval_id": result.get("approval_id"),
                    "approval_summary": result.get("summary"),
                    "tool_results": tool_results,
                }

            if isinstance(result, dict) and result.get("status") in {"blocked", "denied"}:
                return {
                    "reply": "لم يتم تنفيذ الإجراء لأن سياسة الأمان لم تسمح به.",
                    "provider": "agent_loop",
                    "status": result.get("status"),
                    "reason": result.get("reason"),
                    "tool_results": tool_results,
                }

            if result:
                tool_results.append({"tool": next_tool, "result": result, "iteration": iteration})

        if tool_results:
            return {
                "reply": self._synthesize_results(tool_results),
                "provider": "agent_loop",
                "status": "completed",
                "tool_results": tool_results,
            }
        return {
            "reply": "عذراً، لم أتمكن من معالجة طلبك.",
            "provider": "agent_loop",
            "status": "no_action",
            "tool_results": [],
        }

    async def _decide_next_action(
        self, message: str, available: List[str], emotion: str, tier: str = "free",
    ) -> Optional[str]:
        if not available:
            return None
        try:
            from app.infrastructure.ai.provider_router import provider_router
            prompt = (
                f"Available tools: {', '.join(available)}\n"
                f"Message: {message}\nEmotion: {emotion}\n"
                "Return ONE exact tool name or 'done'."
            )
            reply, _provider = await provider_router.route(
                prompt, task="quick_reply", tier=tier,
            )
            if reply:
                normalized = reply.strip().lower()
                for tool in available:
                    if tool.lower() in normalized:
                        return tool
                if "done" in normalized:
                    return None
        except Exception as exc:
            logger.warning("Agent tool selection fallback (%s)", type(exc).__name__)
        return available[0] if available else None

    def _synthesize_results(self, tool_results: List[Dict[str, Any]]) -> str:
        if len(tool_results) == 1:
            return str(tool_results[0].get("result", ""))
        return "\n\n".join(
            f"**{result['tool']}**:\n{result['result']}" for result in tool_results
        )


agent_loop = AgentLoop()
logger.info("Agent Loop initialized with approval-aware execution")
