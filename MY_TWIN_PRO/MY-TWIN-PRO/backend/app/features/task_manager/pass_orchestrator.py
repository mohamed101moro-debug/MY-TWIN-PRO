"""
P.A.S.S. ORCHESTRATOR v6.2 – user-scoped persistence with fail-closed task writes.
"""
import logging
import uuid
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

from app.features.base_plugin import BasePlugin
from app.features.task_manager.priority_engine import priority_engine
from app.features.task_manager.energy_scheduler import energy_scheduler
from app.features.task_manager.habit_intelligence import habit_intelligence
from app.features.task_manager.calendar_ai import calendar_ai
from app.features.task_manager.context_awareness import context_awareness
from app.features.task_manager.proactive_ai import proactive_ai
from app.features.task_manager.daily_planner import daily_planner
from app.features.task_manager.pass_memory import pass_memory

logger = logging.getLogger(__name__)


class PASSOrchestrator(BasePlugin):
    def __init__(self):
        super().__init__(name="PASS", version="6.2.0")
        self.tasks_cache: Dict[str, List[Dict]] = {}
        self.calendar_events: Dict[str, List[Dict]] = {}
        self.priority = priority_engine
        self.energy_sched = energy_scheduler
        self.habit = habit_intelligence
        self.calendar = calendar_ai
        self.context = context_awareness
        self.proactive = proactive_ai
        self.planner = daily_planner
        self.memory = pass_memory

    async def _inject_dependencies(self):
        ai = self.ai.route if hasattr(self, "ai") and self.ai else None
        mem = self._memory_client
        for engine in [self.priority, self.calendar, self.context, self.proactive, self.planner]:
            engine.ai_route = ai
        for engine in [self.habit, self.context, self.memory]:
            engine.memory_client = mem

    @property
    def plugin_id(self) -> str: return "pass"
    @property
    def plugin_name_ar(self) -> str: return "المدير التنفيذي الرقمي"
    @property
    def plugin_name_en(self) -> str: return "Life Executive"

    def _get_db(self):
        try:
            from app.infrastructure.database.supabase_client import get_db
            return get_db()
        except Exception as exc:
            logger.warning("PASS database unavailable (%s)", type(exc).__name__)
            return None

    async def _fetch_tasks_from_db(self, user_id: str) -> Optional[List[Dict]]:
        db = self._get_db()
        if not db:
            return None
        try:
            result = db.table("tasks").select("*").eq("user_id", user_id).order(
                "created_at", desc=True
            ).execute()
            return result.data or []
        except Exception as exc:
            logger.warning("PASS task fetch failed (%s)", type(exc).__name__)
            return None

    async def _insert_task_to_db(self, user_id: str, task: Dict) -> bool:
        db = self._get_db()
        if not db:
            return False
        try:
            result = db.table("tasks").insert({
                "id": task["id"],
                "user_id": user_id,
                "title": task["title"],
                "due_date": task.get("due_date"),
                "priority": task.get("priority", "medium"),
                "status": task.get("status", "pending"),
                "created_at": task.get("created_at"),
            }).select("id").execute()
            return bool(result.data)
        except Exception as exc:
            logger.warning("PASS task insert failed (%s)", type(exc).__name__)
            return False

    async def _update_task_in_db(self, user_id: str, task_id: str, updates: Dict) -> bool:
        db = self._get_db()
        if not db:
            return False
        try:
            result = db.table("tasks").update(updates).eq(
                "id", task_id
            ).eq("user_id", user_id).select("id").execute()
            return bool(result.data)
        except Exception as exc:
            logger.warning("PASS task update failed (%s)", type(exc).__name__)
            return False

    async def _delete_task_from_db(self, user_id: str, task_id: str) -> bool:
        db = self._get_db()
        if not db:
            return False
        try:
            result = db.table("tasks").delete().eq(
                "id", task_id
            ).eq("user_id", user_id).select("id").execute()
            return bool(result.data)
        except Exception as exc:
            logger.warning("PASS task delete failed (%s)", type(exc).__name__)
            return False

    async def create_task(
        self, user_id: str, title: str, due_date: str = "",
        priority: str = "medium",
    ) -> Dict:
        if not user_id or not title or len(title) > 180:
            return {"error": "invalid_task"}
        if priority not in {"low", "medium", "high"}:
            return {"error": "invalid_priority"}
        await self._inject_dependencies()
        task = {
            "id": str(uuid.uuid4()),
            "title": title.strip(),
            "due_date": due_date,
            "priority": priority,
            "status": "pending",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if not await self._insert_task_to_db(user_id, task):
            return {"error": "task_store_unavailable", "persisted": False}

        memory_saved = False
        try:
            await self.memory.save_task(user_id, task)
            memory_saved = True
        except Exception as exc:
            logger.warning("PASS task memory sync deferred (%s)", type(exc).__name__)

        self.tasks_cache.setdefault(user_id, []).append(task)
        return {"task": task, "persisted": True, "memory_saved": memory_saved}

    async def list_tasks(self, user_id: str) -> Dict:
        await self._inject_dependencies()
        tasks = await self._fetch_tasks_from_db(user_id)
        if tasks is None:
            return {"error": "task_store_unavailable"}
        self.tasks_cache[user_id] = tasks
        sorted_tasks = self.priority.sort_by_priority(tasks, 50)
        return {"tasks": sorted_tasks, "total": len(sorted_tasks)}

    async def complete_task(self, user_id: str, task_id: str) -> Dict:
        completed_at = datetime.now(timezone.utc).isoformat()
        if not await self._update_task_in_db(
            user_id, task_id, {"status": "completed", "completed_at": completed_at}
        ):
            return {"error": "task_not_found_or_store_unavailable"}
        task = next(
            (item for item in self.tasks_cache.get(user_id, []) if item.get("id") == task_id),
            {"id": task_id, "status": "completed", "completed_at": completed_at},
        )
        task["status"] = "completed"
        task["completed_at"] = completed_at
        try:
            await self.memory.complete_task(user_id, task)
        except Exception as exc:
            logger.warning("PASS completion memory sync deferred (%s)", type(exc).__name__)
        return {"task": task, "persisted": True}

    async def reopen_task(self, user_id: str, task_id: str) -> Dict:
        if not await self._update_task_in_db(
            user_id, task_id, {"status": "pending", "completed_at": None}
        ):
            return {"error": "task_not_found_or_store_unavailable"}
        task = next(
            (item for item in self.tasks_cache.get(user_id, []) if item.get("id") == task_id),
            {"id": task_id},
        )
        task["status"] = "pending"
        task.pop("completed_at", None)
        return {"task": task, "persisted": True}

    async def delete_task(self, user_id: str, task_id: str) -> Dict:
        if not await self._delete_task_from_db(user_id, task_id):
            return {"error": "task_not_found_or_store_unavailable"}
        self.tasks_cache[user_id] = [
            item for item in self.tasks_cache.get(user_id, []) if item.get("id") != task_id
        ]
        return {"message": "تم الحذف", "persisted": True}

    async def get_dashboard(self, user_id: str) -> Dict:
        await self._inject_dependencies()
        tasks = await self._fetch_tasks_from_db(user_id)
        if tasks is None:
            return {"error": "task_store_unavailable"}
        habits = await self.habit.get_daily_habits(user_id)
        weather = await self._get_weather("Cairo")
        suggestions = await self.proactive.generate_suggestions(user_id, tasks, habits, weather)
        plan = self.planner.build_daily_plan(tasks, habits, weather, 60)
        return {
            "tasks": tasks, "habits": habits, "weather": weather,
            "suggestions": suggestions, "daily_plan": plan,
        }

    async def _get_weather(self, city: str) -> Dict:
        try:
            from app.features.task_manager.external_services import get_weather
            return await get_weather(city) or {}
        except Exception:
            return {}

    def register_routes(self, app: Any) -> bool:
        try:
            from app.api.routes.task_manager_routes import router
            app.include_router(router)
            return True
        except Exception:
            return False


pass_assistant = PASSOrchestrator()
