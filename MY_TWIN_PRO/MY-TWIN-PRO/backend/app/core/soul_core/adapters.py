"""Adapters للمحركات الموجودة + InteractionPipelineEngine (القرارات هنا، لا في النواة)."""
import logging, time
from typing import Any, Dict, Optional
from .contract import EngineState, EngineMetrics, KernelContext, SoulEvent
logger = logging.getLogger("soul_core.adapters")

class LegacyEngineAdapter:
    """يلف أي محرك قديم بعقد ISoulEngine بدون إعادة كتابة."""
    def __init__(self, id: str, name: str, version: str, handles: list, fn):
        self.id, self.name, self.version, self.handles, self._fn = id, name, version, handles, fn
        self.state = EngineState.CREATED
        self._m = EngineMetrics(version=version); self._t0 = time.time()
    async def initialize(self, ctx: KernelContext): self.ctx = ctx; self.state = EngineState.READY
    async def start(self): self.state = EngineState.RUNNING; self._m.last_heartbeat = time.time()
    async def stop(self): self.state = EngineState.STOPPED
    async def pause(self): self.state = EngineState.PAUSED
    async def resume(self): self.state = EngineState.RUNNING
    async def handle(self, event: SoulEvent) -> Dict[str, Any]:
        self._m.handle_count += 1; self._m.last_heartbeat = time.time()
        if event.name == "kernel_ping": return {"pong": self.id}
        try: return await self._fn(event, self.ctx)
        except Exception as e:
            self._m.error_count += 1
            logger.warning("Legacy engine %s failed (%s)", self.id, type(e).__name__)
            return {"error": "engine_execution_failed", "engine": self.id}
    def heartbeat(self): self._m.uptime_s = time.time() - self._t0; return self._m
    def serialize(self): return None
    def restore(self, snap): pass

def build_legacy_engines():
    async def mem_fn(ev, ctx):
        from app.memory.unified_memory import unified_memory_engine as m
        return await m.store_engine_output(ev.user_id, ev.payload.get("engine", "custom"), ev.payload.get("output", {}))
    async def emo_fn(ev, ctx):
        from app.twin_state.unified_emotion import unified_emotion_engine as e
        return await e.analyze(user_id=ev.user_id, text=ev.payload.get("text", ""), lang=ev.payload.get("lang", "ar"))
    async def sal_fn(ev, ctx):
        from app.twin_state.salience_engine import salience_engine as s
        await s.evaluate_salience(ev.user_id, ev.payload.get("event", {})); return {"salience": "ok"}
    async def exp_fn(ev, ctx):
        from app.twin_state.experience_engine import experience_engine as x
        return await x.process_event(ev.user_id, ev.payload.get("event", {}), ev.payload.get("context"))
    async def id_fn(ev, ctx):
        from app.twin_brain.identity_service import get_identity_context as g
        return await g(ev.user_id, ev.payload.get("lang", "ar"))
    return [
        LegacyEngineAdapter("memory", "UnifiedMemory", "2.1.0", ["memory_store"], mem_fn),
        LegacyEngineAdapter("emotion", "UnifiedEmotion", "2.0.0", ["emotion_analyze"], emo_fn),
        LegacyEngineAdapter("salience", "SalienceEngine", "1.0.0", ["salience_evaluate"], sal_fn),
        LegacyEngineAdapter("experience", "ExperienceEngine", "1.0.0", ["experience_process"], exp_fn),
        LegacyEngineAdapter("identity", "IdentityService", "2.0.0", ["identity_context"], id_fn),
    ]
