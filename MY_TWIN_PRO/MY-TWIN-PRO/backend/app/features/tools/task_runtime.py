"""Durable, user-scoped task DAG runtime backed by transactional Supabase RPCs."""
import json
import logging
import re
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger("twin_task_runtime")
_STEP_KEY = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$")
_TOOL_NAME = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}$")
_MAX_STEPS = 32


class TaskRuntimeError(RuntimeError):
    def __init__(self, code: str, status_code: int = 400):
        super().__init__(code)
        self.code = code
        self.status_code = status_code


class TaskRuntime:
    @staticmethod
    def _data(result: Any) -> Any:
        return getattr(result, "data", None)

    @staticmethod
    def _first(value: Any) -> Optional[Dict[str, Any]]:
        if isinstance(value, list):
            return value[0] if value else None
        return value if isinstance(value, dict) else None

    @staticmethod
    def _db():
        try:
            from app.infrastructure.database.supabase_client import get_db
            db = get_db()
            if db is None:
                raise RuntimeError("database_unavailable")
            return db
        except Exception as exc:
            raise TaskRuntimeError("task_store_unavailable", 503) from exc

    @staticmethod
    def _validate_dag(steps: List[Dict[str, Any]]) -> None:
        if not isinstance(steps, list) or not 1 <= len(steps) <= _MAX_STEPS:
            raise TaskRuntimeError("step_count_out_of_range")
        keys = [step.get("step_key") for step in steps]
        if any(not isinstance(key, str) or not _STEP_KEY.fullmatch(key) for key in keys):
            raise TaskRuntimeError("invalid_step_key")
        if len(set(keys)) != len(keys):
            raise TaskRuntimeError("duplicate_step_key")
        known = set(keys)
        graph: Dict[str, Set[str]] = {}
        for step in steps:
            tool_name = step.get("tool_name")
            message = step.get("message")
            dependencies = step.get("depends_on", [])
            if not isinstance(tool_name, str) or not _TOOL_NAME.fullmatch(tool_name):
                raise TaskRuntimeError("invalid_tool_name")
            if not isinstance(message, str) or not message.strip() or len(message) > 12000:
                raise TaskRuntimeError("invalid_step_message")
            if not isinstance(dependencies, list) or len(dependencies) > _MAX_STEPS:
                raise TaskRuntimeError("invalid_dependencies")
            if any(not isinstance(dep, str) or dep not in known or dep == step["step_key"] for dep in dependencies):
                raise TaskRuntimeError("unknown_or_self_dependency")
            if len(set(dependencies)) != len(dependencies):
                raise TaskRuntimeError("duplicate_dependency")
            graph[step["step_key"]] = set(dependencies)

        visiting: Set[str] = set()
        visited: Set[str] = set()

        def visit(key: str) -> None:
            if key in visiting:
                raise TaskRuntimeError("dependency_cycle")
            if key in visited:
                return
            visiting.add(key)
            for dependency in graph[key]:
                visit(dependency)
            visiting.remove(key)
            visited.add(key)

        for key in graph:
            visit(key)

    async def create_run(
        self, user_id: str, title: str, steps: List[Dict[str, Any]],
        idempotency_key: str,
    ) -> Dict[str, Any]:
        if not user_id:
            raise TaskRuntimeError("authentication_required", 401)
        if not isinstance(title, str) or not title.strip() or len(title) > 180:
            raise TaskRuntimeError("invalid_run_title")
        if not isinstance(idempotency_key, str) or not 8 <= len(idempotency_key) <= 128:
            raise TaskRuntimeError("idempotency_key_required")
        self._validate_dag(steps)

        from app.features.tools.tool_registry import ToolRegistry
        for step in steps:
            if not ToolRegistry.get_metadata(step["tool_name"]):
                raise TaskRuntimeError("tool_not_registered")

        normalized = [{
            "step_key": step["step_key"],
            "tool_name": step["tool_name"],
            "message": step["message"].strip(),
            "depends_on": step.get("depends_on", []),
        } for step in steps]
        try:
            result = self._db().rpc("create_twin_task_run", {
                "p_user_id": user_id,
                "p_title": title.strip(),
                "p_idempotency_key": idempotency_key,
                "p_steps": normalized,
            }).execute()
            payload = self._first(self._data(result))
            if not payload or not payload.get("run"):
                raise RuntimeError("create_rpc_returned_invalid_payload")
            run = payload["run"]
            run["created"] = bool(payload.get("created"))
            return run
        except TaskRuntimeError:
            raise
        except Exception as exc:
            logger.warning("Task run creation failed (%s)", type(exc).__name__)
            raise TaskRuntimeError("task_run_create_failed", 503) from exc

    async def get_run(self, user_id: str, run_id: str) -> Dict[str, Any]:
        try:
            db = self._db()
            run = self._first(self._data(
                db.table("twin_task_runs").select("*").eq("id", run_id)
                .eq("user_id", user_id).limit(1).execute()
            ))
            if not run:
                raise TaskRuntimeError("task_run_not_found", 404)
            steps_result = db.table("twin_task_steps").select(
                "id,step_key,tool_name,depends_on,status,attempts,approval_id,output,error_code,created_at,started_at,finished_at"
            ).eq("run_id", run_id).eq("user_id", user_id).order("created_at").execute()
            run["steps"] = self._data(steps_result) or []
            return run
        except TaskRuntimeError:
            raise
        except Exception as exc:
            logger.warning("Task run read failed (%s)", type(exc).__name__)
            raise TaskRuntimeError("task_store_unavailable", 503) from exc

    async def _claim(self, user_id: str, run_id: str) -> Optional[Dict[str, Any]]:
        try:
            result = self._db().rpc("claim_next_twin_task_step", {
                "p_run_id": run_id, "p_user_id": user_id, "p_lease_seconds": 90,
            }).execute()
            return self._first(self._data(result))
        except Exception as exc:
            logger.warning("Task step claim failed (%s)", type(exc).__name__)
            raise TaskRuntimeError("task_claim_failed", 503) from exc

    async def _transition(
        self, step: Dict[str, Any], user_id: str, status: str,
        approval_id: Optional[str] = None, output: Any = None,
        error_code: Optional[str] = None,
    ) -> None:
        try:
            self._db().rpc("transition_twin_task_step", {
                "p_step_id": step["id"],
                "p_run_id": step["run_id"],
                "p_user_id": user_id,
                "p_lease_token": step["lease_token"],
                "p_status": status,
                "p_approval_id": approval_id,
                "p_output": output,
                "p_error_code": error_code,
            }).execute()
        except Exception as exc:
            logger.error("Task step transition failed (%s)", type(exc).__name__)
            raise TaskRuntimeError("task_transition_failed", 503) from exc

    @staticmethod
    def _safe_output(value: Any) -> Any:
        try:
            encoded = json.dumps(value, ensure_ascii=False, default=str)
            return json.loads(encoded[:12000]) if len(encoded) <= 12000 else {"truncated": True}
        except Exception:
            return {"result_type": type(value).__name__}

    async def advance(self, user_id: str, run_id: str, tier: str, max_steps: int = 8) -> Dict[str, Any]:
        from app.features.tools.tool_executor import tool_executor

        if not 1 <= max_steps <= 8:
            raise TaskRuntimeError("invalid_advance_limit")
        processed = 0
        while processed < max_steps:
            run = await self.get_run(user_id, run_id)
            if run["status"] in {"completed", "failed", "cancelled", "waiting_approval"}:
                return run
            step = await self._claim(user_id, run_id)
            if not step:
                return await self.get_run(user_id, run_id)

            processed += 1
            try:
                result = await tool_executor.execute(
                    tool_name=step["tool_name"],
                    message=step["message"],
                    user_id=user_id,
                    tier=tier,
                )
                if isinstance(result, dict) and result.get("status") == "approval_required":
                    await self._transition(
                        step, user_id, "waiting_approval",
                        approval_id=result.get("approval_id"),
                        output=self._safe_output({"status": "approval_required", "summary": result.get("summary")}),
                    )
                    return await self.get_run(user_id, run_id)
                if result is None or (isinstance(result, dict) and result.get("status") in {"denied", "blocked", "failed"}):
                    code = result.get("reason", "tool_execution_failed") if isinstance(result, dict) else "tool_execution_failed"
                    await self._transition(step, user_id, "failed", output=self._safe_output(result), error_code=str(code))
                    return await self.get_run(user_id, run_id)
                await self._transition(step, user_id, "completed", output=self._safe_output(result))
            except TaskRuntimeError:
                raise
            except Exception as exc:
                logger.warning("Task step execution failed (%s)", type(exc).__name__)
                await self._transition(step, user_id, "failed", error_code="tool_execution_failed")
                return await self.get_run(user_id, run_id)

        return await self.get_run(user_id, run_id)

    async def resolve_approval(
        self, user_id: str, approval_id: str, succeeded: bool,
        output: Any = None, error_code: Optional[str] = None,
    ) -> None:
        try:
            self._db().rpc("resolve_twin_task_approval_step", {
                "p_approval_id": approval_id,
                "p_user_id": user_id,
                "p_succeeded": succeeded,
                "p_output": self._safe_output(output),
                "p_error_code": error_code,
            }).execute()
        except Exception as exc:
            logger.error("Task approval resolution failed (%s)", type(exc).__name__)
            raise TaskRuntimeError("task_approval_resolution_failed", 503) from exc

    async def cancel(self, user_id: str, run_id: str) -> bool:
        try:
            result = self._db().rpc("cancel_twin_task_run", {
                "p_run_id": run_id, "p_user_id": user_id,
            }).execute()
            value = self._data(result)
            return value is True or value == [True]
        except Exception as exc:
            logger.warning("Task run cancellation failed (%s)", type(exc).__name__)
            raise TaskRuntimeError("task_cancel_failed", 503) from exc


task_runtime = TaskRuntime()
