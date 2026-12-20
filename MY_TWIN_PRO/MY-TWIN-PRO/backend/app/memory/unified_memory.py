"""
Unified Memory Engine v2.1 – استخدام service_role بشكل صحيح
"""
import logging, asyncio, json, re, uuid
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone, timedelta
from collections import Counter

logger = logging.getLogger("unified_memory")

ENTITY_CATEGORY_PREFIX = "__TCMA_ENTITY__:"
MAX_ENTITY_BYTES = 65536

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
            memories = [m for m in memories if not str(m.get("arabic_category") or "").startswith(ENTITY_CATEGORY_PREFIX)]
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
            memories = [m for m in memories if not str(m.get("arabic_category") or "").startswith(ENTITY_CATEGORY_PREFIX)]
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
            return [
                row for row in (result.data or [])
                if not str(row.get("arabic_category") or "").startswith(ENTITY_CATEGORY_PREFIX)
            ]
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
        return (await self.retrieve(user_id, capability, limit=limit)).get("memories", [])
    async def get_on_this_day(self, user_id, limit=5):
        if not DB_AVAILABLE: return []
        db = get_db(); now = datetime.now(timezone.utc)
        res = db.table(TABLE_NAME).select("*").eq("user_id", user_id).order("created_at", desc=True).limit(300).execute()
        out = []
        for m in (res.data or []):
            try:
                dt = datetime.fromisoformat(m.get("created_at",""))
                if (dt.month, dt.day) == (now.month, now.day) and dt.year < now.year and not str(m.get("arabic_category") or "").startswith(ENTITY_CATEGORY_PREFIX): out.append(m)
            except Exception: pass
        return out[:limit]
    async def get_most_used_capability(self, user_id):
        if not DB_AVAILABLE: return ""
        res = get_db().table(TABLE_NAME).select("arabic_category").eq("user_id", user_id).limit(500).execute()
        freq = {}
        for r in (res.data or []):
            k = r.get("arabic_category") or ""
            if k and not k.startswith(ENTITY_CATEGORY_PREFIX): freq[k] = freq.get(k, 0) + 1
        return max(freq, key=freq.get) if freq else ""

    @staticmethod
    def _entity_category(entity_type: str) -> str:
        if not isinstance(entity_type, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", entity_type):
            raise ValueError("invalid_entity_type")
        return f"{ENTITY_CATEGORY_PREFIX}{entity_type}"

    @staticmethod
    def _owner_from_entity_id(entity_id: str, payload: Optional[Dict[str, Any]] = None) -> str:
        """Resolve the owner from an explicit payload or the canonical UUID key prefix."""
        explicit_owner = payload.get("user_id") if isinstance(payload, dict) else None
        key_owner = None
        if isinstance(entity_id, str) and len(entity_id) >= 36:
            candidate, suffix = entity_id[:36], entity_id[36:]
            try:
                key_owner = str(uuid.UUID(candidate))
                if suffix and not suffix.startswith("_"):
                    raise ValueError("entity_owner_missing")
            except (TypeError, ValueError, AttributeError):
                key_owner = None
        try:
            owner_id = str(uuid.UUID(explicit_owner)) if explicit_owner else (
                key_owner or str(uuid.UUID(entity_id))
            )
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValueError("entity_owner_missing") from exc
        if key_owner and owner_id != key_owner:
            raise PermissionError("entity_owner_mismatch")
        return owner_id

    @staticmethod
    def _assert_active_entity_owner(db, user_id: str) -> None:
        result = db.table("profiles").select("id,status,deleted_at").eq(
            "id", user_id
        ).limit(1).execute()
        row = (getattr(result, "data", None) or [None])[0]
        if not row or row.get("status") != "active" or row.get("deleted_at"):
            raise PermissionError("entity_owner_not_active")

    async def store_entity(self, entity_type: str, entity_id: str, data: Dict[str, Any]) -> str:
        """Append a structured, owner-scoped entity snapshot to the canonical TCMA store."""
        if not DB_AVAILABLE:
            raise RuntimeError("memory_store_unavailable")
        if not isinstance(entity_id, str) or not entity_id.strip() or len(entity_id) > 200:
            raise ValueError("invalid_entity_id")
        if not isinstance(data, dict):
            raise ValueError("entity_payload_must_be_object")
        category = self._entity_category(entity_type)
        owner_id = self._owner_from_entity_id(entity_id, data)
        payload = dict(data)
        if payload.get("user_id") not in (None, owner_id):
            raise PermissionError("entity_owner_mismatch")
        payload["user_id"] = owner_id
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)
        if len(encoded.encode("utf-8")) > MAX_ENTITY_BYTES:
            raise ValueError("entity_payload_too_large")
        db = get_db()
        self._assert_active_entity_owner(db, owner_id)
        result = db.table(TABLE_NAME).insert({
            "user_id": owner_id,
            "expressed_text": f"[TCMA_ENTITY] {entity_type}",
            "expressed_emotion": "neutral",
            "real_emotion": "neutral",
            "intensity": 0.5,
            "confidence": 1.0,
            "valence": 0.0,
            "trigger": entity_id,
            "cultural_context": encoded,
            "arabic_category": category,
            "importance": 50,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).select("id").execute()
        rows = getattr(result, "data", None) or []
        if not rows:
            raise RuntimeError("memory_entity_write_failed")
        return str(rows[0].get("id") or "")

    async def get_entity(self, entity_type: str, entity_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Read the newest structured entity snapshot, always scoped to its owner."""
        if not DB_AVAILABLE:
            raise RuntimeError("memory_store_unavailable")
        category = self._entity_category(entity_type)
        owner_id = self._owner_from_entity_id(entity_id)
        if user_id is not None and self._owner_from_entity_id(user_id) != owner_id:
            raise PermissionError("entity_owner_mismatch")
        db = get_db()
        self._assert_active_entity_owner(db, owner_id)
        result = db.table(TABLE_NAME).select(
            "trigger,cultural_context,created_at"
        ).eq("user_id", owner_id).eq("arabic_category", category).eq(
            "trigger", entity_id
        ).order("created_at", desc=True).limit(1).execute()
        rows = getattr(result, "data", None) or []
        if not rows:
            return None
        try:
            payload = json.loads(rows[0].get("cultural_context") or "{}")
        except (TypeError, ValueError) as exc:
            logger.error("Malformed TCMA entity snapshot (%s)", type(exc).__name__)
            return None
        return payload if isinstance(payload, dict) else None

    async def get_entity_list(self, entity_type: str, user_id: str) -> List[Dict[str, Any]]:
        """List the newest snapshot for each entity belonging to one active user."""
        if not DB_AVAILABLE:
            raise RuntimeError("memory_store_unavailable")
        category = self._entity_category(entity_type)
        owner_id = self._owner_from_entity_id(user_id)
        db = get_db()
        self._assert_active_entity_owner(db, owner_id)
        result = db.table(TABLE_NAME).select(
            "trigger,cultural_context,created_at"
        ).eq("user_id", owner_id).eq("arabic_category", category).order(
            "created_at", desc=True
        ).limit(500).execute()
        latest: Dict[str, Dict[str, Any]] = {}
        for row in getattr(result, "data", None) or []:
            entity_key = str(row.get("trigger") or "")
            if not entity_key or entity_key in latest:
                continue
            try:
                payload = json.loads(row.get("cultural_context") or "{}")
            except (TypeError, ValueError):
                continue
            if isinstance(payload, dict):
                payload.setdefault("entity_id", entity_key)
                latest[entity_key] = payload
        return list(latest.values())

    async def append_to_entity(
        self, entity_type: str, entity_id: str, field_name: str, value: Any,
    ) -> str:
        """Append one value to a list field and persist a new immutable snapshot."""
        if not isinstance(field_name, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", field_name):
            raise ValueError("invalid_entity_field")
        current = await self.get_entity(entity_type, entity_id)
        if current is None:
            raise LookupError("memory_entity_not_found")
        values = current.get(field_name)
        if values is None:
            values = []
        if not isinstance(values, list):
            raise ValueError("entity_field_is_not_a_list")
        current[field_name] = [*values, value]
        return await self.store_entity(entity_type, entity_id, current)

unified_memory_engine = UnifiedMemoryEngine()
logger.info("✅ Unified Memory Engine v2.1 ready")
