"""Account lifecycle routes and fail-closed deletion worker.

Deletion is delayed for 30 days. The worker is intentionally not scheduled or
invoked by application startup. It requires a live-schema preflight, an atomic
lease claim, storage cleanup, complete owner-scoped row deletion, and Auth
deletion before the profile is finally removed.
"""
import logging
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies.auth import get_current_user_id, get_pending_deletion_user_id
from app.core.account_data_inventory import (
    ACCOUNT_TABLES,
    ACCOUNT_PROFILE_REQUIRED_COLUMNS,
    DELETION_USER_TABLES,
    EXPORT_TABLES,
    EXPORT_PAGE_SIZE,
    EXPORT_MAX_RECORDS,
)
from app.infrastructure.database.supabase_client import get_db
from app.infrastructure.storage.file_storage import BUCKET, FileStorageError, file_storage

logger = logging.getLogger("account_routes")
router = APIRouter(prefix="/api/account", tags=["account"])

GRACE_PERIOD_DAYS = 30
LEASE_MINUTES = 30
CLEANUP_BATCH_SIZE = 25
STORAGE_REMOVE_BATCH_SIZE = 100
EXPORT_MAX_FILE_LINKS = 1000
EXPORT_FILE_URL_TTL_SECONDS = 3600


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _sanitize_export_value(value: Any) -> Any:
    """Recursively remove credentials and provider tokens from exported objects."""
    sensitive_fragments = (
        "password", "secret", "authorization", "access_token", "refresh_token",
        "service_role", "api_key", "push_token", "purchase_token", "token_hash",
        "private_key", "client_secret", "fingerprint_hash",
    )
    if isinstance(value, dict):
        safe = {}
        for key, item in value.items():
            normalized = str(key).lower()
            if any(fragment in normalized for fragment in sensitive_fragments):
                continue
            safe[key] = _sanitize_export_value(item)
        return safe
    if isinstance(value, list):
        return [_sanitize_export_value(item) for item in value]
    return value


def _ordered_query(query, order_columns: tuple[str, ...]):
    for index, column in enumerate(order_columns):
        query = query.order(column, desc=(index == 0))
    return query


def _fetch_export_table(db, table, user_id: str) -> list[dict]:
    """Read all owner-scoped rows with deterministic keyset-compatible ordering.

    Range pagination is bounded. The primary key is always the final ordering
    suffix, so rows sharing the business timestamp cannot be skipped or repeated.
    """
    rows: dict[tuple, dict] = {}
    owner_filter = table.owner_columns
    if len(owner_filter) == 1:
        owner_predicate = lambda query: query.eq(owner_filter[0], user_id)
    else:
        clauses = ",".join(f"{column}.eq.{user_id}" for column in owner_filter)
        owner_predicate = lambda query: query.or_(clauses)

    offset = 0
    while True:
        query = db.table(table.name).select("*")
        query = owner_predicate(query)
        query = _ordered_query(query, table.order_columns)
        page = query.range(offset, offset + EXPORT_PAGE_SIZE - 1).execute().data or []
        if not page:
            break
        for row in page:
            key = tuple(row.get(column) for column in table.primary_key)
            rows[key] = {key: value for key, value in row.items() if key not in table.sensitive_columns}
            if len(rows) > EXPORT_MAX_RECORDS:
                raise HTTPException(
                    status_code=413,
                    detail=f"EXPORT_LIMIT_EXCEEDED:{table.name}",
                )
        if len(page) < EXPORT_PAGE_SIZE:
            break
        offset += EXPORT_PAGE_SIZE
    return [_sanitize_export_value(row) for row in rows.values()]


@router.delete("/delete")
async def delete_account(user_id: str = Depends(get_current_user_id)):
    db = get_db()
    try:
        result = (
            db.table("profiles")
            .select("id,status,deleted_at,deletion_started_at")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        profile = (result.data or [None])[0]
        if not profile:
            raise HTTPException(status_code=404, detail="الحساب غير موجود")
        if profile.get("status") == "pending_deletion" and profile.get("deleted_at"):
            return {
                "status": "pending_deletion",
                "deletion_date": profile["deleted_at"],
                "restore_possible": profile.get("deletion_started_at") is None,
            }
        if profile.get("status") != "active" or profile.get("deleted_at"):
            raise HTTPException(status_code=409, detail="حالة الحساب لا تسمح بطلب الحذف")

        deletion_date = _iso(_utc_now() + timedelta(days=GRACE_PERIOD_DAYS))
        updated = (
            db.table("profiles")
            .update({"status": "pending_deletion", "deleted_at": deletion_date})
            .eq("id", user_id)
            .eq("status", "active")
            .is_("deleted_at", "null")
            .is_("deletion_started_at", "null")
            .execute()
        )
        if not updated.data:
            raise HTTPException(status_code=409, detail="تغيرت حالة الحساب؛ أعد تحميل الحالة")
        return {
            "status": "pending_deletion",
            "message": "تم جدولة حذف الحساب. يمكنك استعادته قبل موعد الحذف النهائي.",
            "deletion_date": deletion_date,
            "restore_possible": True,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("account deletion request failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="تعذر جدولة حذف الحساب") from exc


@router.post("/restore")
async def restore_account(user_id: str = Depends(get_pending_deletion_user_id)):
    db = get_db()
    try:
        updated = (
            db.table("profiles")
            .update({
                "status": "active",
                "deleted_at": None,
                "deletion_started_at": None,
            })
            .eq("id", user_id)
            .eq("status", "pending_deletion")
            .is_("deletion_started_at", "null")
            .execute()
        )
        if not updated.data:
            raise HTTPException(status_code=409, detail="تعذر استعادة الحساب؛ قد تكون المعالجة النهائية بدأت")
        return {"status": "active", "message": "تمت استعادة الحساب"}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("account restore failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="تعذر استعادة الحساب") from exc


@router.get("/export")
async def export_all_data(user_id: str = Depends(get_current_user_id)):
    """Export every inventoried user-owned table; any table failure aborts the export."""
    db = get_db()
    try:
        profile_result = (
            db.table("profiles")
            .select("*")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        profile = (profile_result.data or [None])[0]
        if not profile:
            raise HTTPException(status_code=404, detail="الحساب غير موجود")
        exported = {"profile": _sanitize_export_value(profile)}
        counts = {"profile": 1}
        for export_key, table in EXPORT_TABLES.items():
            rows = _fetch_export_table(db, table, user_id)
            if export_key == "files":
                rows = _attach_export_file_urls(user_id, rows)
            exported[export_key] = rows
            counts[export_key] = len(rows)
        total_records = sum(counts.values())
        return {
            "schema_version": "mytwin.account-export.v1",
            "user_id": user_id,
            "exported_at": _iso(_utc_now()),
            "total_records": total_records,
            "record_counts": counts,
            "file_export": {
                "mode": "temporary_signed_download_urls",
                "expires_in_seconds": EXPORT_FILE_URL_TTL_SECONDS,
                "max_files": EXPORT_MAX_FILE_LINKS,
            },
            "data": exported,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("account export failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="تعذر إكمال تصدير البيانات؛ لم يتم إرجاع تصدير جزئي.",
        ) from exc


def _attach_export_file_urls(user_id: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach owner-scoped, one-hour download URLs; never return a metadata-only file export."""
    if len(rows) > EXPORT_MAX_FILE_LINKS:
        raise HTTPException(
            status_code=413,
            detail="عدد الملفات يتجاوز الحد الآمن لإنشاء روابط التصدير دفعة واحدة.",
        )
    for row in rows:
        file_id = row.get("id")
        if not file_id:
            raise HTTPException(status_code=503, detail="تعذر التحقق من أحد ملفات التصدير")
        try:
            signed = file_storage.signed_download_url(
                user_id,
                str(file_id),
                expires_in=EXPORT_FILE_URL_TTL_SECONDS,
            )
        except FileStorageError as exc:
            logger.warning("account export file URL failed (%s)", exc.code)
            raise HTTPException(
                status_code=503,
                detail="تعذر تجهيز روابط تنزيل ملفات التصدير.",
            ) from exc
        url = signed.get("url")
        ttl = signed.get("expires_in")
        if not url or ttl != EXPORT_FILE_URL_TTL_SECONDS:
            raise HTTPException(status_code=503, detail="تعذر تجهيز روابط تنزيل ملفات التصدير")
        row["download_url"] = url
        row["download_url_expires_at"] = _iso(_utc_now() + timedelta(seconds=ttl))
    return rows


def _preflight_account_schema(db) -> None:
    """Validate every owner column and profile lifecycle field before deleting anyone."""
    db.table("profiles").select(",".join(ACCOUNT_PROFILE_REQUIRED_COLUMNS)).limit(0).execute()
    for table_name in DELETION_USER_TABLES:
        table = ACCOUNT_TABLES[table_name]
        db.table(table_name).select(",".join(table.owner_columns)).limit(0).execute()
    db.table("user_files").select("bucket_id,object_path,user_id").limit(0).execute()
    db.table("gift_codes").select("id,used_by").limit(0).execute()


def _renew_lease(db, user_id: str, lease_value: str) -> str:
    new_value = _iso(_utc_now())
    result = (
        db.table("profiles")
        .update({"deletion_started_at": new_value})
        .eq("id", user_id)
        .eq("status", "pending_deletion")
        .eq("deletion_started_at", lease_value)
        .select("id")
        .execute()
    )
    if not result.data:
        raise RuntimeError("account_deletion_lease_lost")
    return new_value


def _claim_account(db, profile: dict, cutoff: str) -> str | None:
    current_lease = profile.get("deletion_started_at")
    now = _utc_now()
    if current_lease:
        parsed = current_lease
        if isinstance(parsed, str):
            parsed = datetime.fromisoformat(parsed.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        if parsed > now - timedelta(minutes=LEASE_MINUTES):
            return None
    lease = _iso(now)
    query = (
        db.table("profiles")
        .update({"deletion_started_at": lease})
        .eq("id", profile["id"])
        .eq("status", "pending_deletion")
        .lte("deleted_at", cutoff)
    )
    if current_lease is None:
        query = query.is_("deletion_started_at", "null")
    else:
        query = query.eq("deletion_started_at", current_lease)
    claimed = query.select("id").execute()
    return lease if claimed.data else None


def _remove_user_storage(db, user_id: str, lease: str) -> str:
    lease = _renew_lease(db, user_id, lease)
    result = (
        db.table("user_files")
        .select("bucket_id,object_path")
        .eq("user_id", user_id)
        .execute()
    )
    grouped: dict[str, list[str]] = defaultdict(list)
    for row in result.data or []:
        bucket = row.get("bucket_id")
        path = row.get("object_path")
        if (
            bucket != BUCKET
            or not path
            or not str(path).startswith(f"{user_id}/")
            or any(part in {"", ".", ".."} for part in str(path).split("/"))
        ):
            raise RuntimeError("user_file_storage_scope_violation")
        grouped[BUCKET].append(str(path))
    for bucket, paths in grouped.items():
        for start in range(0, len(paths), STORAGE_REMOVE_BATCH_SIZE):
            lease = _renew_lease(db, user_id, lease)
            db.storage.from_(bucket).remove(paths[start:start + STORAGE_REMOVE_BATCH_SIZE])
    return lease


def _delete_auth_user(db, user_id: str) -> None:
    admin = db.auth.admin
    try:
        admin.get_user_by_id(user_id)
    except Exception as exc:
        status = getattr(exc, "status", None) or getattr(exc, "status_code", None)
        code = str(getattr(exc, "code", "")).lower()
        message = str(exc).lower()
        if status == 404 or code == "user_not_found" or "user not found" in message:
            return
        raise
    admin.delete_user(user_id)


def _purge_account_rows(db, user_id: str, lease: str) -> str:
    for table_name in DELETION_USER_TABLES:
        lease = _renew_lease(db, user_id, lease)
        table = ACCOUNT_TABLES[table_name]
        for owner_column in table.owner_columns:
            db.table(table_name).delete().eq(owner_column, user_id).execute()
    # Gift codes are shared inventory. Preserve the code but remove the deleted
    # account's identifying redemption pointer.
    lease = _renew_lease(db, user_id, lease)
    db.table("gift_codes").update({"used_by": None}).eq("used_by", user_id).execute()
    return lease


async def run_deletion_cleanup() -> int:
    """Process due accounts once. Errors are surfaced so the scheduler can alert/retry."""
    db = get_db()
    _preflight_account_schema(db)
    cutoff = _iso(_utc_now())
    due = (
        db.table("profiles")
        .select("id,deleted_at,deletion_started_at")
        .eq("status", "pending_deletion")
        .lte("deleted_at", cutoff)
        .or_(f"deletion_started_at.is.null,deletion_started_at.lt.{_iso(_utc_now() - timedelta(minutes=LEASE_MINUTES))}")
        .order("deleted_at")
        .limit(CLEANUP_BATCH_SIZE)
        .execute()
    )
    deleted_count = 0
    failures = []
    for profile in due.data or []:
        user_id = profile["id"]
        lease = _claim_account(db, profile, cutoff)
        if not lease:
            continue
        try:
            lease = _remove_user_storage(db, user_id, lease)
            lease = _purge_account_rows(db, user_id, lease)
            lease = _renew_lease(db, user_id, lease)
            _delete_auth_user(db, user_id)
            # Auth deletion may cascade this row; the explicit delete is safe if
            # it remains and keeps behavior correct for non-cascading installations.
            remaining_profile = (
                db.table("profiles").select("id").eq("id", user_id).limit(1).execute()
            )
            if remaining_profile.data:
                lease = _renew_lease(db, user_id, lease)
                removed_profile = (
                    db.table("profiles")
                    .delete()
                    .eq("id", user_id)
                    .eq("status", "pending_deletion")
                    .eq("deletion_started_at", lease)
                    .select("id")
                    .execute()
                )
                if not removed_profile.data:
                    raise RuntimeError("account_profile_delete_not_confirmed")
            deleted_count += 1
            logger.info("account deletion completed")
        except Exception as exc:
            failures.append(type(exc).__name__)
            logger.error("account deletion failed; retry lease retained (%s)", type(exc).__name__)
    if failures:
        raise RuntimeError(f"account_cleanup_incomplete:{len(failures)}")
    return deleted_count


logger.info("Account lifecycle routes initialized; cleanup worker is not auto-started")
