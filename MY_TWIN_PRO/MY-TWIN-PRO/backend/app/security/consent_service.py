"""Explicit, expiring user consent for sensor and perception scopes."""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

ALLOWED_SCOPES = {"camera", "microphone", "screen", "location", "calendar", "activity"}


class ConsentStoreUnavailable(RuntimeError):
    pass


class ConsentRequired(PermissionError):
    pass


class ConsentService:
    @staticmethod
    def _db():
        try:
            from app.infrastructure.database.supabase_client import get_db
            db = get_db()
            if db is None:
                raise RuntimeError("database_unavailable")
            return db
        except Exception as exc:
            raise ConsentStoreUnavailable("consent_store_unavailable") from exc

    async def set_consent(
        self, user_id: str, scope: str, granted: bool, expires_in_days: int = 30,
    ) -> Dict[str, Any]:
        if scope not in ALLOWED_SCOPES:
            raise ValueError("unsupported_consent_scope")
        now = datetime.now(timezone.utc)
        expiry = now + timedelta(days=max(1, min(int(expires_in_days), 30))) if granted else now
        row = {
            "user_id": user_id,
            "scope": scope,
            "granted": bool(granted),
            "granted_at": now.isoformat() if granted else None,
            "expires_at": expiry.isoformat(),
            "updated_at": now.isoformat(),
        }
        try:
            result = self._db().table("user_consents").upsert(
                row, on_conflict="user_id,scope"
            ).select("scope,granted,granted_at,expires_at,updated_at").execute()
            data = getattr(result, "data", None) or []
            if not data:
                raise RuntimeError("consent_write_empty")
            return data[0] if isinstance(data, list) else data
        except Exception as exc:
            raise ConsentStoreUnavailable("consent_write_failed") from exc

    async def get_consent(self, user_id: str, scope: str) -> Optional[Dict[str, Any]]:
        if scope not in ALLOWED_SCOPES:
            raise ValueError("unsupported_consent_scope")
        try:
            result = self._db().table("user_consents").select(
                "scope,granted,expires_at,updated_at"
            ).eq("user_id", user_id).eq("scope", scope).limit(1).execute()
            data = getattr(result, "data", None) or []
            return data[0] if data else None
        except Exception as exc:
            raise ConsentStoreUnavailable("consent_read_failed") from exc

    async def require_consent(self, user_id: str, scope: str) -> Dict[str, Any]:
        record = await self.get_consent(user_id, scope)
        if not record or record.get("granted") is not True:
            raise ConsentRequired(f"{scope}_consent_required")
        expiry = record.get("expires_at")
        if not expiry or datetime.fromisoformat(str(expiry).replace("Z", "+00:00")) <= datetime.now(timezone.utc):
            raise ConsentRequired(f"{scope}_consent_expired")
        return record

    async def list_consents(self, user_id: str) -> List[Dict[str, Any]]:
        try:
            result = self._db().table("user_consents").select(
                "scope,granted,granted_at,expires_at,updated_at"
            ).eq("user_id", user_id).order("scope").execute()
            return getattr(result, "data", None) or []
        except Exception as exc:
            raise ConsentStoreUnavailable("consent_read_failed") from exc


consent_service = ConsentService()
