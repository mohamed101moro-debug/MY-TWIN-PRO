"""Persistent, user-owned approval records for sensitive agent actions."""
import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger("approval_service")
APPROVAL_TTL_SECONDS = 300


class ApprovalStoreUnavailable(RuntimeError):
    pass


class ApprovalService:
    @staticmethod
    def _first(result: Any) -> Optional[Dict[str, Any]]:
        data = getattr(result, "data", None)
        if isinstance(data, list):
            return data[0] if data else None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _db():
        try:
            from app.infrastructure.database.supabase_client import get_db
            db = get_db()
            if db is None:
                raise RuntimeError("database_unavailable")
            return db
        except Exception as exc:
            raise ApprovalStoreUnavailable("approval_store_unavailable") from exc

    async def create(
        self, user_id: str, tool_name: str, risk_level: str,
        summary: str, payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        if not user_id or not tool_name:
            raise ValueError("approval_identity_required")
        normalized_payload = {
            "message": str(payload.get("message", ""))[:12000],
            "tier": str(payload.get("tier", "free")),
        }
        encoded = json.dumps(normalized_payload, ensure_ascii=False, sort_keys=True)
        payload_hash = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        idempotency_key = hashlib.sha256(
            f"{user_id}:{tool_name}:{payload_hash}".encode("utf-8")
        ).hexdigest()
        db = self._db()

        existing = self._first(
            db.table("action_approvals").select("*")
            .eq("user_id", user_id)
            .eq("idempotency_key", idempotency_key)
            .eq("status", "pending")
            .limit(1).execute()
        )
        if existing:
            return existing

        now = datetime.now(timezone.utc)
        row = {
            "user_id": user_id,
            "tool_name": tool_name,
            "risk_level": risk_level,
            "summary": summary[:500],
            "payload": normalized_payload,
            "payload_hash": payload_hash,
            "idempotency_key": idempotency_key,
            "status": "pending",
            "created_at": now.isoformat(),
            "expires_at": (now + timedelta(seconds=APPROVAL_TTL_SECONDS)).isoformat(),
        }
        try:
            created = self._first(db.table("action_approvals").insert(row).execute())
            if not created:
                raise RuntimeError("approval_insert_returned_no_record")
            return created
        except Exception as exc:
            # Resolve an insert race by returning the already-created pending record.
            existing = self._first(
                db.table("action_approvals").select("*")
                .eq("user_id", user_id)
                .eq("idempotency_key", idempotency_key)
                .eq("status", "pending")
                .limit(1).execute()
            )
            if existing:
                return existing
            raise ApprovalStoreUnavailable("approval_create_failed") from exc

    async def get(self, approval_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        db = self._db()
        return self._first(
            db.table("action_approvals").select("*")
            .eq("id", approval_id).eq("user_id", user_id).limit(1).execute()
        )

    async def approve(self, approval_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        record = await self.get(approval_id, user_id)
        if not record or record.get("status") != "pending":
            return None
        if datetime.fromisoformat(record["expires_at"].replace("Z", "+00:00")) <= datetime.now(timezone.utc):
            self._db().table("action_approvals").update({"status": "expired"}).eq(
                "id", approval_id
            ).eq("user_id", user_id).eq("status", "pending").execute()
            return None
        now = datetime.now(timezone.utc).isoformat()
        return self._first(
            self._db().table("action_approvals").update({
                "status": "approved", "resolved_at": now,
            }).eq("id", approval_id).eq("user_id", user_id).eq("status", "pending").select("*").execute()
        )

    async def deny(self, approval_id: str, user_id: str) -> bool:
        result = self._db().table("action_approvals").update({
            "status": "denied", "resolved_at": datetime.now(timezone.utc).isoformat(),
        }).eq("id", approval_id).eq("user_id", user_id).eq("status", "pending").execute()
        return bool(getattr(result, "data", None))

    async def claim(self, approval_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        return self._first(
            self._db().table("action_approvals").update({"status": "executing"}).eq(
                "id", approval_id
            ).eq("user_id", user_id).eq("status", "approved").select("*").execute()
        )

    async def complete(self, approval_id: str, user_id: str, result_summary: str) -> None:
        self._db().table("action_approvals").update({
            "status": "executed",
            "executed_at": datetime.now(timezone.utc).isoformat(),
            "result_summary": result_summary[:500],
        }).eq("id", approval_id).eq("user_id", user_id).eq("status", "executing").execute()

    async def fail(self, approval_id: str, user_id: str, error_code: str) -> None:
        self._db().table("action_approvals").update({
            "status": "failed", "error_code": error_code[:80],
        }).eq("id", approval_id).eq("user_id", user_id).eq("status", "executing").execute()

    async def list_pending(self, user_id: str) -> List[Dict[str, Any]]:
        db = self._db()
        result = db.table("action_approvals").select(
            "id,tool_name,risk_level,summary,status,created_at,expires_at"
        ).eq("user_id", user_id).eq("status", "pending").order(
            "created_at", desc=True
        ).limit(50).execute()
        return getattr(result, "data", None) or []


approval_service = ApprovalService()
