"""
Unified Memory Engine v2.1 – استخدام service_role بشكل صحيح
"""
import logging, asyncio, uuid, json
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
    async def store(self, user_id: str, content: str, reply: str, emotion: str = "neutral", importance: int = 50, lang: str = "ar", category: Optional[str] = None, related_to: Optional[List[str]] = None) -> Optional[str]:
        if not DB_AVAILABLE: return None
        try:
            import json
            db = get_db()
            related_links = [
                item.strip()[:128] for item in (related_to or [])
                if isinstance(item, str) and item.strip()
            ][:20]
            memory_context = {
                "assistant_reply": str(reply or "")[:1500],
                "language": str(lang or "ar")[:8],
                "related_to": related_links,
            }
            payload = {
                "user_id": user_id, "expressed_text": content[:500],
                "cultural_context": json.dumps(memory_context, ensure_ascii=False),
                "expressed_emotion": emotion, "real_emotion": emotion,
                "intensity": importance / 100, "confidence": 0.7,
                "valence": 0.2 if emotion in ["joy", "love"] else -0.2 if emotion in ["sadness", "fear", "anger"] else 0.0,
                "importance": importance, "created_at": datetime.now(timezone.utc).isoformat(),
            }
            if category:
                payload["arabic_category"] = str(category)[:64]
            result = db.table(TABLE_NAME).insert(payload).execute()
            memory_id = result.data[0]["id"] if result.data else ""
            if memory_id and related_links:
                try:
                    from app.memory.graph.memory_graph import ensure_node, create_edge
                    await ensure_node(
                        memory_id, "emotional_memory", user_id,
                        content_summary=str(content or "")[:240],
                    )
                    target_types = {
                        "person": "person_reference",
                        "goal": "goal",
                        "project": "project",
                        "dream": "dream",
                        "memory": "emotional_memory",
                        "topic": "topic",
                    }
                    for link in related_links:
                        if ":" not in link:
                            continue
                        kind, target_id = link.split(":", 1)
                        target_type = target_types.get(kind.strip().lower())
                        target_id = target_id.strip()[:128]
                        if not target_type or not target_id or target_id == memory_id:
                            continue
                        await ensure_node(
                            target_id, target_type, user_id,
                            content_summary=f"{target_type}:{target_id}"[:240],
                        )
                        await create_edge(
                            user_id, memory_id, "emotional_memory",
                            target_id, target_type, "related_to",
                            weight=1.0,
                            metadata={"origin": "user_memory_store", "label": kind[:32]},
                        )
                except Exception as graph_exc:
                    logger.warning(
                        "Memory graph relation persistence failed (%s)",
                        type(graph_exc).__name__,
                    )
            return memory_id
        except Exception as exc:
            logger.error("memory_store_failed (%s)", type(exc).__name__)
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
                "cultural_context": json_output[:20000], "arabic_category": engine_name,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            result = db.table(TABLE_NAME).insert(payload).execute()
            logger.info(f"📊 {engine_name} output stored for {user_id}")
            return result.data[0]["id"] if result.data else None
        except Exception as exc:
            logger.error("store_engine_output_failed (%s)", type(exc).__name__)
            return None

    async def retrieve(self, user_id: str, query: str, current_emotion: str = "neutral", limit: int = 5, include_engine_outputs: bool = False, strict: bool = False) -> Dict[str, Any]:
        if not DB_AVAILABLE:
            if strict: raise RuntimeError("memory_store_unavailable")
            return {"memories": [], "count": 0}
        try:
            db = get_db()
            result = db.table(TABLE_NAME).select("*").eq("user_id", user_id).order("created_at", desc=True).limit(50).execute()
            memories = result.data or []
            memories = [
                m for m in memories
                if not str(m.get("expressed_text") or "").startswith("[ENTITY:")
                and (include_engine_outputs or not str(m.get("expressed_text") or "").startswith("[ENGINE:"))
            ]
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
            formatted = []
            for memory in top:
                try:
                    metadata = json.loads(memory.get("cultural_context") or "{}")
                except (TypeError, ValueError):
                    metadata = {}
                if not isinstance(metadata, dict):
                    metadata = {}
                related = metadata.get("related_to")
                formatted.append({
                    "id": memory.get("id"),
                    "content": memory.get("expressed_text", ""),
                    "emotion": memory.get("real_emotion", "neutral"),
                    "importance": memory.get("importance", 50),
                    "created_at": memory.get("created_at"),
                    "assistant_reply": str(metadata.get("assistant_reply") or "")[:1500],
                    "related_to": related if isinstance(related, list) else [],
                    "language": str(metadata.get("language") or "ar")[:8],
                })
            return {"memories": formatted, "count": len(formatted)}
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
            memories = [
                m for m in (result.data or [])
                if not str(m.get("expressed_text") or "").startswith(("[ENTITY:", "[ENGINE:"))
            ]
            emotions = [m.get("real_emotion", "neutral") for m in memories]
            counter = Counter(emotions)
            total = len(emotions)
            return {"dominant_emotion": counter.most_common(1)[0][0] if counter else "neutral", "distribution": {k: round(v/total, 2) for k, v in counter.items()} if total else {}, "total": total}
        except Exception: return {}

    async def get_core_memories(self, user_id: str, limit: int = 12) -> List[Dict[str, Any]]:
        if not DB_AVAILABLE: return []
        try:
            db = get_db()
            result = db.table(TABLE_NAME).select("*").eq("user_id", user_id).gte("importance", 70).order("created_at", desc=True).limit(min(max(int(limit), 1), 100) * 3).execute()
            return [
                row for row in (result.data or [])
                if not str(row.get("expressed_text") or "").startswith(("[ENTITY:", "[ENGINE:"))
            ][:min(max(int(limit), 1), 100)]
        except Exception as e: return []

    async def get_memory_count(self, user_id: str) -> int:
        if not DB_AVAILABLE: return 0
        try:
            db = get_db()
            result = db.table(TABLE_NAME).select("id,expressed_text").eq("user_id", user_id).limit(10000).execute()
            rows = [
                row for row in (result.data or [])
                if not str(row.get("expressed_text") or "").startswith(("[ENTITY:", "[ENGINE:"))
            ]
            return len(rows)
        except: return 0

    async def get_core_memory_count(self, user_id: str) -> int:
        if not DB_AVAILABLE: return 0
        try:
            db = get_db()
            result = db.table(TABLE_NAME).select("id,expressed_text").eq("user_id", user_id).gte("importance", 80).limit(10000).execute()
            return sum(
                1 for row in (result.data or [])
                if not str(row.get("expressed_text") or "").startswith(("[ENTITY:", "[ENGINE:"))
            )
        except: return 0

    async def get_engine_outputs(self, user_id, engine_name, limit=5, strict=False):
        """Return only records owned by the requested engine namespace."""
        if not DB_AVAILABLE:
            if strict: raise RuntimeError("memory_store_unavailable")
            return []
        try:
            safe_limit = max(1, min(int(limit), 100))
            result = get_db().table(TABLE_NAME).select(
                "id,expressed_text,cultural_context,real_emotion,importance,created_at,arabic_category"
            ).eq("user_id", user_id).eq(
                "arabic_category", engine_name
            ).order("created_at", desc=True).limit(safe_limit).execute()
            rows = getattr(result, "data", None) or []
            return [{
                "id": row.get("id"),
                "content": row.get("cultural_context") or row.get("expressed_text", ""),
                "preview": row.get("expressed_text", ""),
                "emotion": row.get("real_emotion", "neutral"),
                "importance": row.get("importance", 40),
                "created_at": row.get("created_at"),
            } for row in rows if isinstance(row, dict)]
        except Exception as exc:
            logger.warning("Engine memory read failed for %s (%s)", engine_name, type(exc).__name__)
            if strict: raise RuntimeError("engine_memory_read_failed") from exc
            return []
    @staticmethod
    def _entity_owner_id(entity_id, data=None):
        """Resolve a canonical owner id; never infer ownership from arbitrary text."""
        if isinstance(data, dict) and data.get("user_id"):
            return str(data["user_id"])
        candidate = str(entity_id or "").split("_", 1)[0]
        try:
            return str(uuid.UUID(candidate))
        except (TypeError, ValueError, AttributeError):
            return None

    @staticmethod
    def _entity_row_id(user_id: str, entity_type: str, entity_id: str) -> str:
        key = f"soulsync:entity:{user_id}:{entity_type}:{entity_id}"
        return str(uuid.uuid5(uuid.NAMESPACE_URL, key))

    @staticmethod
    def _decode_entity_row(row):
        import json
        raw = row.get("cultural_context")
        if not isinstance(raw, str):
            return None
        try:
            value = json.loads(raw)
        except (TypeError, ValueError):
            return None
        if not isinstance(value, dict) or value.get("_record_kind") != "entity":
            return None
        return value

    async def store_entity(self, entity_type: str, entity_id: str, data: Dict[str, Any]):
        """Persist a typed entity snapshot in the canonical TCMA memory table."""
        if not DB_AVAILABLE or not isinstance(data, dict):
            return None
        entity_type = str(entity_type or "").strip()[:48]
        entity_id = str(entity_id or "").strip()[:240]
        user_id = self._entity_owner_id(entity_id, data)
        if not entity_type or not entity_id or not user_id:
            return None
        if data.get("user_id") and str(data["user_id"]) != user_id:
            return None
        try:
            import json
            append_types = {
                "reflection_insights", "environment_state", "project",
                "image_history", "dream_history", "session_history",
            }
            # Collection-like records commonly use user_id as the logical
            # collection key; each save must append, not overwrite prior history.
            append_snapshot = entity_id == user_id and entity_type in append_types
            row_id = (
                str(uuid.uuid4())
                if append_snapshot
                else self._entity_row_id(user_id, entity_type, entity_id)
            )
            snapshot = dict(data)
            if append_snapshot:
                snapshot["_append_only"] = True
            snapshot["user_id"] = user_id
            snapshot["_entity_id"] = entity_id
            snapshot["_entity_type"] = entity_type
            snapshot["_record_kind"] = "entity"
            now = datetime.now(timezone.utc).isoformat()
            payload = {
                "id": row_id,
                "user_id": user_id,
                "expressed_text": f"[ENTITY:{entity_type}] {str(data.get('title') or data.get('name') or entity_id)[:300]}",
                "expressed_emotion": str(data.get("emotion") or "neutral")[:40],
                "real_emotion": str(data.get("emotion") or "neutral")[:40],
                "intensity": 0.5,
                "confidence": 0.8,
                "importance": max(1, min(int(data.get("importance", 50) or 50), 100)),
                "cultural_context": json.dumps(snapshot, ensure_ascii=False, default=str),
                "arabic_category": f"entity:{entity_type}"[:64],
                "created_at": now,
            }
            result = get_db().table(TABLE_NAME).upsert(payload, on_conflict="id").execute()
            return row_id if getattr(result, "data", None) else None
        except Exception as exc:
            logger.warning("Entity memory write failed for %s (%s)", entity_type, type(exc).__name__)
            return None

    async def get_entity(self, entity_type: str, entity_id: str):
        if not DB_AVAILABLE:
            return None
        entity_type = str(entity_type or "").strip()[:48]
        entity_id = str(entity_id or "").strip()[:240]
        user_id = self._entity_owner_id(entity_id)
        if not entity_type or not entity_id or not user_id:
            return None
        try:
            row_id = self._entity_row_id(user_id, entity_type, entity_id)
            result = (
                get_db().table(TABLE_NAME)
                .select("id,user_id,arabic_category,cultural_context")
                .eq("id", row_id)
                .eq("user_id", user_id)
                .eq("arabic_category", f"entity:{entity_type}"[:64])
                .limit(1)
                .execute()
            )
            rows = getattr(result, "data", None) or []
            decoded = self._decode_entity_row(rows[0]) if rows else None
            if not decoded or decoded.get("_entity_id") != entity_id:
                return None
            return {k: v for k, v in decoded.items() if not k.startswith("_")}
        except Exception as exc:
            logger.warning("Entity memory read failed for %s (%s)", entity_type, type(exc).__name__)
            return None

    async def get_entity_list(self, entity_type: str, user_id: str):
        if not DB_AVAILABLE or not user_id:
            return []
        entity_type = str(entity_type or "").strip()[:48]
        if not entity_type:
            return []
        try:
            result = (
                get_db().table(TABLE_NAME)
                .select("id,user_id,arabic_category,cultural_context,created_at")
                .eq("user_id", str(user_id))
                .eq("arabic_category", f"entity:{entity_type}"[:64])
                .order("created_at", desc=True)
                .limit(300)
                .execute()
            )
            values = []
            for row in (getattr(result, "data", None) or []):
                decoded = self._decode_entity_row(row)
                if not decoded or decoded.get("user_id") != str(user_id):
                    continue
                if decoded.get("_entity_type") != entity_type:
                    continue
                if decoded.get("_list_entry") is True:
                    values.append(decoded.get("entry"))
                else:
                    values.append({k: v for k, v in decoded.items() if not k.startswith("_")})
            return values
        except Exception as exc:
            logger.warning("Entity list read failed for %s (%s)", entity_type, type(exc).__name__)
            return []

    async def append_to_list(self, list_name: str, user_id: str, entry: Any):
        if not user_id or not list_name:
            return None
        list_entry_id = str(uuid.uuid4())
        payload = {
            "user_id": str(user_id),
            "_list_entry": True,
            "entry": entry,
            "appended_at": datetime.now(timezone.utc).isoformat(),
        }
        return await self.store_entity(str(list_name), list_entry_id, payload)

    async def store_interaction(self, user_id: str, category: str, topic: str, analysis: Dict, plan: Dict):
        interaction_id = str(uuid.uuid4())
        return await self.store_entity(
            f"interaction:{str(category or 'general')[:32]}",
            interaction_id,
            {
                "user_id": str(user_id),
                "topic": str(topic or "")[:500],
                "analysis": analysis if isinstance(analysis, dict) else {},
                "plan": plan if isinstance(plan, dict) else {},
                "created_at": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def get_recent_interactions(self, user_id: str, limit: int = 50):
        rows = await self.get_entity_list("interaction:life_coach", user_id)
        return rows[:max(1, min(int(limit), 100))]

    async def get_active_goals(self, user_id: str):
        if not DB_AVAILABLE or not user_id:
            return []
        try:
            result = (
                get_db().table("user_goals")
                .select("*")
                .eq("user_id", str(user_id))
                .neq("status", "completed")
                .order("updated_at", desc=True)
                .limit(100)
                .execute()
            )
            return getattr(result, "data", None) or []
        except Exception as exc:
            logger.warning("Active goal read failed (%s)", type(exc).__name__)
            return []

    async def get_emotional_state(self, user_id: str) -> str:
        patterns = await self.get_patterns(user_id, days=7)
        return str(patterns.get("dominant_emotion") or "neutral")

    async def get_identity_traits(self, user_id: str):
        if not DB_AVAILABLE or not user_id:
            return []
        try:
            result = (
                get_db().table("identity_model")
                .select("traits")
                .eq("user_id", str(user_id))
                .order("created_at", desc=True)
                .limit(1)
                .execute()
            )
            rows = getattr(result, "data", None) or []
            traits = rows[0].get("traits") if rows else []
            return traits if isinstance(traits, list) else []
        except Exception as exc:
            logger.warning("Identity trait read failed (%s)", type(exc).__name__)
            return []

    async def get_user_context(self, user_id: str):
        context = {"energy": 50, "bond_level": 50}
        if not DB_AVAILABLE or not user_id:
            return context
        try:
            db = get_db()
            profile = db.table("profiles").select("twin_energy").eq("id", str(user_id)).limit(1).execute()
            profiles = getattr(profile, "data", None) or []
            if profiles:
                context["energy"] = profiles[0].get("twin_energy", 50)
        except Exception:
            pass
        try:
            db = get_db()
            relationship = (
                db.table("relationship_memory")
                .select("bond_level,trust,openness,stage")
                .eq("user_id", str(user_id))
                .order("created_at", desc=True)
                .limit(1)
                .execute()
            )
            rows = getattr(relationship, "data", None) or []
            if rows:
                context.update({
                    "bond_level": rows[0].get("bond_level", 50),
                    "trust": rows[0].get("trust", 50),
                    "openness": rows[0].get("openness", 50),
                    "relationship_stage": rows[0].get("stage", "stranger"),
                })
        except Exception:
            pass
        context["dominant_emotion"] = await self.get_emotional_state(user_id)
        context["identity_traits"] = await self.get_identity_traits(user_id)
        return context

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
        res = db.table(TABLE_NAME).select("*").eq("user_id", user_id).order("created_at", desc=True).limit(500).execute()
        out = []
        for m in (res.data or []):
            if str(m.get("expressed_text") or "").startswith(("[ENTITY:", "[ENGINE:")):
                continue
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
            if k and not str(k).startswith("entity:"):
                freq[k] = freq.get(k, 0) + 1
        return max(freq, key=freq.get) if freq else ""
unified_memory_engine = UnifiedMemoryEngine()
logger.info("✅ Unified Memory Engine v2.1 ready")
