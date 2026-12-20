"""
Unified Memory Engine v2.1 – استخدام service_role بشكل صحيح
"""
import logging, asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone, timedelta
from collections import Counter

logger = logging.getLogger("unified_memory")

try:
    from app.infrastructure.database.supabase_client import get_db
    DB_AVAILABLE = True
except ImportError:
    DB_AVAILABLE = False

TABLE_NAME = "emotional_memory"

class UnifiedMemoryEngine:
    async def store(self, user_id: str, content: str, reply: str, emotion: str = "neutral", importance: int = 50, lang: str = "ar", category: Optional[str] = None) -> Optional[str]:
        if not DB_AVAILABLE: return None
        try:
            db = get_db()
            payload = {
                "user_id": user_id, "expressed_text": content[:500],
                "expressed_emotion": emotion, "real_emotion": emotion,
                "intensity": importance / 100, "confidence": 0.7,
                "valence": 0.2 if emotion in ["joy", "love"] else -0.2 if emotion in ["sadness", "fear", "anger"] else 0.0,
                "importance": importance, "created_at": datetime.now(timezone.utc).isoformat(),
            }
            if category:
                payload["arabic_category"] = str(category)[:64]
            result = db.table(TABLE_NAME).insert(payload).execute()
            return result.data[0]["id"] if result.data else ""
        except Exception as e:
            logger.error(f"تخزين الذاكرة فشل: {e}")
            return None

    async def store_engine_output(self, user_id: str, engine_name: str, output: Dict[str, Any]) -> Optional[str]:
        if not DB_AVAILABLE: return None
        try:
            import json
            db = get_db()
            json_output = json.dumps(output, ensure_ascii=False, default=str)
            label = f"[ENGINE:{engine_name}]"
            payload = {
                "user_id": user_id, "expressed_text": f"{label} {json_output[:500]}",
                "expressed_emotion": output.get("mood", output.get("emotion", "neutral")),
                "real_emotion": output.get("mood", output.get("emotion", "neutral")),
                "intensity": output.get("energy", output.get("overall_energy", 0.5)),
                "confidence": output.get("confidence", 0.8), "importance": 40,
                "cultural_context": json_output[:500], "arabic_category": engine_name,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            result = db.table(TABLE_NAME).insert(payload).execute()
            logger.info(f"📊 {engine_name} output stored for {user_id}")
            return result.data[0]["id"] if result.data else None
        except Exception as e:
            logger.error(f"store_engine_output failed: {e}")
            return None

    async def retrieve(self, user_id: str, query: str, current_emotion: str = "neutral", limit: int = 5, include_engine_outputs: bool = False, strict: bool = False) -> Dict[str, Any]:
        if not DB_AVAILABLE:
            if strict: raise RuntimeError("memory_store_unavailable")
            return {"memories": [], "count": 0}
        try:
            db = get_db()
            result = db.table(TABLE_NAME).select("*").eq("user_id", user_id).order("created_at", desc=True).limit(50).execute()
            memories = result.data or []
            if not include_engine_outputs:
                memories = [m for m in memories if not str(m.get("expressed_text") or "").startswith("[ENGINE:")]
            try:
                from app.features.economy.tier_gate import memory_days
                _md = await memory_days(user_id, db)
                if _md and _md < 999:
                    _cut = (datetime.now(timezone.utc) - timedelta(days=_md)).isoformat()
                    memories = [m for m in memories if (m.get("created_at") or "") >= _cut]
            except Exception:
                pass
            scored = []
            for m in memories:
                score = m.get("importance", 50)
                if m.get("real_emotion") == current_emotion: score += 20
                created = m.get("created_at", "")
                if created:
                    try:
                        dt = datetime.fromisoformat(created)
                        days_ago = (datetime.now(timezone.utc) - dt).days
                        score -= days_ago * 0.1
                    except: pass
                scored.append({**m, "_score": score})
            scored.sort(key=lambda x: x["_score"], reverse=True)
            top = scored[:limit]
            return {"memories": [{"id": m.get("id"), "content": m.get("expressed_text", ""), "emotion": m.get("real_emotion", "neutral"), "importance": m.get("importance", 50), "created_at": m.get("created_at")} for m in top], "count": len(top)}
        except Exception as e:
            logger.error(f"استرجاع الذاكرة فشل: {e}")
            if strict: raise RuntimeError("memory_retrieval_failed") from e
            return {"memories": [], "count": 0}

    async def get_patterns(self, user_id: str, days: int = 14) -> Dict[str, Any]:
        if not DB_AVAILABLE: return {}
        try:
            db = get_db()
            cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
            result = db.table(TABLE_NAME).select("*").eq("user_id", user_id).gte("created_at", cutoff).execute()
            memories = result.data or []
            emotions = [m.get("real_emotion", "neutral") for m in memories]
            counter = Counter(emotions)
            total = len(emotions)
            return {"dominant_emotion": counter.most_common(1)[0][0] if counter else "neutral", "distribution": {k: round(v/total, 2) for k, v in counter.items()} if total else {}, "total": total}
        except Exception: return {}

    async def get_core_memories(self, user_id: str, limit: int = 12) -> List[Dict[str, Any]]:
        if not DB_AVAILABLE: return []
        try:
            db = get_db()
            result = db.table(TABLE_NAME).select("*").eq("user_id", user_id).gte("importance", 70).order("created_at", desc=True).limit(limit).execute()
            return result.data or []
        except Exception as e: return []

    async def get_memory_count(self, user_id: str) -> int:
        if not DB_AVAILABLE: return 0
        try:
            db = get_db()
            result = db.table(TABLE_NAME).select("id", count="exact").eq("user_id", user_id).execute()
            return result.count if hasattr(result, 'count') else len(result.data or [])
        except: return 0

    async def get_core_memory_count(self, user_id: str) -> int:
        if not DB_AVAILABLE: return 0
        try:
            db = get_db()
            result = db.table(TABLE_NAME).select("id", count="exact").eq("user_id", user_id).gte("importance", 80).execute()
            return result.count if hasattr(result, 'count') else len(result.data or [])
        except: return 0

    async def get_engine_outputs(self, user_id, engine_name, limit=5, strict=False):
        """Return only records owned by the requested engine namespace."""
        if not DB_AVAILABLE:
            if strict: raise RuntimeError("memory_store_unavailable")
            return []
        try:
            safe_limit = max(1, min(int(limit), 100))
            result = get_db().table(TABLE_NAME).select(
                "id,expressed_text,real_emotion,importance,created_at,arabic_category"
            ).eq("user_id", user_id).eq(
                "arabic_category", engine_name
            ).order("created_at", desc=True).limit(safe_limit).execute()
            rows = getattr(result, "data", None) or []
            return [{
                "id": row.get("id"),
                "content": row.get("expressed_text", ""),
                "emotion": row.get("real_emotion", "neutral"),
                "importance": row.get("importance", 40),
                "created_at": row.get("created_at"),
            } for row in rows if isinstance(row, dict)]
        except Exception as exc:
            logger.warning("Engine memory read failed for %s (%s)", engine_name, type(exc).__name__)
            if strict: raise RuntimeError("engine_memory_read_failed") from exc
            return []
    async def get_capability_memories(self, user_id, capability, limit=10):
        """Return only memories explicitly tagged for this capability and owner.

        Capability memory must not alias the user's entire recent memory stream:
        doing so duplicates every memory into every workspace and creates false
        cross-capability links in the client orchestrator.
        """
        if not DB_AVAILABLE or not user_id or not str(capability).strip():
            return []
        try:
            safe_limit = max(1, min(int(limit), 100))
            db = get_db()
            query = (
                db.table(TABLE_NAME)
                .select("id,user_id,expressed_text,real_emotion,importance,created_at,arabic_category")
                .eq("user_id", user_id)
                .eq("arabic_category", str(capability).strip()[:64])
                .order("created_at", desc=True)
            )
            try:
                from app.features.economy.tier_gate import memory_days
                retention_days = await memory_days(user_id, db)
                if retention_days and retention_days < 999:
                    cutoff = (
                        datetime.now(timezone.utc) - timedelta(days=retention_days)
                    ).isoformat()
                    query = query.gte("created_at", cutoff)
            except Exception:
                # Retention service availability must not broaden owner/category scope.
                pass
            result = query.limit(safe_limit).execute()
            return [
                row for row in (getattr(result, "data", None) or [])
                if isinstance(row, dict)
                and row.get("user_id") == user_id
                and row.get("arabic_category") == str(capability).strip()[:64]
            ]
        except Exception as exc:
            logger.warning(
                "Capability memory read failed for %s (%s)",
                str(capability)[:64],
                type(exc).__name__,
            )
            return []
    async def get_on_this_day(self, user_id, limit=5):
        if not DB_AVAILABLE: return []
        db = get_db(); now = datetime.now(timezone.utc)
        res = db.table(TABLE_NAME).select("*").eq("user_id", user_id).order("created_at", desc=True).limit(300).execute()
        out = []
        for m in (res.data or []):
            try:
                dt = datetime.fromisoformat(m.get("created_at",""))
                if (dt.month, dt.day) == (now.month, now.day) and dt.year < now.year: out.append(m)
            except Exception: pass
        return out[:limit]
    async def get_most_used_capability(self, user_id):
        if not DB_AVAILABLE: return ""
        res = get_db().table(TABLE_NAME).select("arabic_category").eq("user_id", user_id).limit(500).execute()
        freq = {}
        for r in (res.data or []):
            k = r.get("arabic_category") or ""
            if k: freq[k] = freq.get(k, 0) + 1
        return max(freq, key=freq.get) if freq else ""
unified_memory_engine = UnifiedMemoryEngine()
logger.info("✅ Unified Memory Engine v2.1 ready")

# TCMA feature adapter implementation pending CI-backed verification.
