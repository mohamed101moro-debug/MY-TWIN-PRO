"""Per-user TCMA retention cleanup with tier-aware, owner-scoped deletion."""
import logging
from datetime import datetime, timezone, timedelta
from typing import Any, Dict

from app.infrastructure.database.supabase_client import get_db

logger = logging.getLogger(__name__)

# Delete dependent records before their parent social nodes.
TCMA_TABLES = (
    "raw_conversation_archive",
    "emotional_memory",
    "reflection_insights",
    "memory_graph_edges",
    "memory_graph_nodes",
    "person_emotion_links",
    "person_nodes",
)

RETENTION_DAYS = {
    "free": 3,
    "plus": 14,
    "premium": 30,
    "pro": 90,
    "yearly": 365,
}

# A social node remains relevant while it is being mentioned, not merely
# while the original row is young.
RETENTION_TIMESTAMP_COLUMN = {"person_nodes": "last_mentioned"}


async def run_memory_cleanup(dry: bool = False) -> Dict[str, Any]:
    """Apply each profile's own retention window; never sweep another tier."""
    db = get_db()
    result: Dict[str, Any] = {
        "emergency": False,
        "tables_cleaned": 0,
        "total_deleted": 0,
        "users_processed": 0,
        "errors": [],
        "dry_run": dry,
    }

    try:
        total_size = 0
        for table in TCMA_TABLES:
            try:
                count_result = db.table(table).select("id", count="exact").execute()
                total_size += int(getattr(count_result, "count", 0) or 0)
            except Exception as exc:
                logger.warning("TCMA count failed for %s (%s)", table, type(exc).__name__)

        result["emergency"] = total_size > 100000
        if result["emergency"]:
            # Emergency mode is an operational signal, not permission to
            # shorten paid users' retention windows.
            logger.warning(
                "TCMA storage threshold reached (%s rows); tier retention remains enforced",
                total_size,
            )

        offset = 0
        page_size = 500
        while True:
            page = db.table("profiles").select("id,tier").range(
                offset, offset + page_size - 1
            ).execute()
            profiles = getattr(page, "data", None) or []
            if not profiles:
                break

            for profile in profiles:
                user_id = profile.get("id")
                if not user_id:
                    continue
                tier = str(profile.get("tier") or "free").lower()
                days = RETENTION_DAYS.get(tier, RETENTION_DAYS["free"])
                cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
                result["users_processed"] += 1

                for table in TCMA_TABLES:
                    timestamp_column = RETENTION_TIMESTAMP_COLUMN.get(table, "created_at")
                    try:
                        query = db.table(table).delete().eq(
                            "user_id", user_id
                        ).lt(timestamp_column, cutoff)
                        deleted_result = query.execute() if not dry else None
                        if deleted_result is not None:
                            deleted = len(getattr(deleted_result, "data", None) or [])
                            if deleted:
                                result["tables_cleaned"] += 1
                                result["total_deleted"] += deleted
                    except Exception as exc:
                        logger.warning(
                            "TCMA retention failed for %s (%s)",
                            table,
                            type(exc).__name__,
                        )
                        result["errors"].append({
                            "table": table,
                            "user_id": str(user_id),
                            "error": type(exc).__name__,
                        })

            if len(profiles) < page_size:
                break
            offset += page_size

        logger.info(
            "TCMA retention completed: %s rows from %s table/user operations",
            result["total_deleted"],
            result["tables_cleaned"],
        )
        return result
    except Exception as exc:
        logger.error("TCMA retention failed (%s)", type(exc).__name__)
        result["errors"].append({"error": type(exc).__name__})
        return result


async def cleanup_user_memory(user_id: str, dry: bool = False) -> Dict[str, Any]:
    """Apply retention to exactly one owner for user-scoped maintenance calls."""
    db = get_db()
    result: Dict[str, Any] = {
        "emergency": False,
        "tables_cleaned": 0,
        "total_deleted": 0,
        "users_processed": 0,
        "errors": [],
        "dry_run": dry,
    }
    if not user_id:
        result["errors"].append({"error": "missing_user_id"})
        return result

    try:
        profile_result = db.table("profiles").select("id,tier").eq(
            "id", user_id
        ).limit(1).execute()
        profile = (getattr(profile_result, "data", None) or [None])[0]
        if not profile:
            result["errors"].append({"error": "profile_not_found"})
            return result

        tier = str(profile.get("tier") or "free").lower()
        days = RETENTION_DAYS.get(tier, RETENTION_DAYS["free"])
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        result["users_processed"] = 1

        for table in TCMA_TABLES:
            timestamp_column = RETENTION_TIMESTAMP_COLUMN.get(table, "created_at")
            try:
                if not dry:
                    deleted_result = db.table(table).delete().eq(
                        "user_id", user_id
                    ).lt(timestamp_column, cutoff).execute()
                    deleted = len(getattr(deleted_result, "data", None) or [])
                    if deleted:
                        result["tables_cleaned"] += 1
                        result["total_deleted"] += deleted
            except Exception as exc:
                logger.warning(
                    "User TCMA retention failed for %s (%s)",
                    table,
                    type(exc).__name__,
                )
                result["errors"].append({
                    "table": table,
                    "error": type(exc).__name__,
                })
        return result
    except Exception as exc:
        logger.error("User TCMA retention failed (%s)", type(exc).__name__)
        result["errors"].append({"error": type(exc).__name__})
        return result


async def get_storage_stats() -> Dict[str, Any]:
    """Return aggregate row counts for the TCMA retention-managed tables."""
    db = get_db()
    stats: Dict[str, int] = {}
    total = 0
    for table in TCMA_TABLES:
        try:
            count_result = db.table(table).select("id", count="exact").execute()
            count = int(getattr(count_result, "count", 0) or 0)
            stats[table] = count
            total += count
        except Exception:
            stats[table] = -1
    stats["total"] = total
    return stats


logger.info("TCMA per-user retention service initialized")
