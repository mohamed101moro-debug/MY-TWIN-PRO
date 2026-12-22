"""Billing routes with server verification, idempotent token claims, and exact restore."""
import hashlib
import hmac
import logging
import os
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, Field

from app.api.dependencies.auth import get_current_user_id
from app.infrastructure.database.supabase_client import get_db

logger = logging.getLogger("billing_routes")
router = APIRouter(prefix="/api/billing", tags=["billing"])

TIER_MAP = {
    "mytwin_plus_monthly": {"tier": "plus", "duration_days": 30},
    "mytwin_premium_monthly": {"tier": "premium", "duration_days": 30},
    "mytwin_pro_semiannual": {"tier": "pro", "duration_days": 183},
    "mytwin_yearly_annual": {"tier": "yearly", "duration_days": 365},
}


def _internal_ok(key: Optional[str]) -> bool:
    expected = os.getenv("SOUL_SYNC_INTERNAL_KEY", "")
    return bool(expected) and hmac.compare_digest(key or "", expected)


class PurchaseRequest(BaseModel):
    product_id: str = Field(..., min_length=3, max_length=60)
    purchase_token: str = Field(..., min_length=10, max_length=1000)


class TemporaryUpgradeRequest(BaseModel):
    user_id: str = Field(..., min_length=3)
    tier: str = Field(..., min_length=2)
    duration_days: int = Field(1, ge=1, le=30)


def _first(result):
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


@router.post("/verify")
async def verify_purchase(body: PurchaseRequest, user_id: str = Depends(get_current_user_id)):
    info = TIER_MAP.get(body.product_id)
    if not info:
        raise HTTPException(400, "INVALID_PRODUCT")

    from app.domain.billing.play_verifier import verify_subscription_details
    verification = await verify_subscription_details(body.product_id, body.purchase_token)
    if not verification:
        raise HTTPException(402, "PURCHASE_NOT_VERIFIED")

    db = get_db()
    if db is None:
        raise HTTPException(503, "PURCHASE_STORE_UNAVAILABLE")

    tier = info["tier"]
    days = info["duration_days"]
    token_hash = hashlib.sha256(body.purchase_token.encode("utf-8")).hexdigest()
    from app.domain.billing.subscription_service import upgrade_subscription
    now = datetime.now(timezone.utc)
    expires_at = verification["expires_at"]
    subscription_id = "play_" + token_hash[:24]

    try:
        existing_history = _first(
            db.table("purchase_history").select(
                "id,user_id,tier,product_id,expires_at,verification_status"
            ).eq("token_hash", token_hash).limit(1).execute()
        )
    except Exception as exc:
        logger.warning("Purchase history lookup failed (%s)", type(exc).__name__)
        raise HTTPException(503, "PURCHASE_STORE_UNAVAILABLE") from exc

    if existing_history and existing_history.get("user_id") != user_id:
        raise HTTPException(409, "TOKEN_ALREADY_USED")

    # A verified token may renew with a later store expiry. Sync that exact
    # expiry instead of extending a locally guessed duration on every restore.
    if existing_history and existing_history.get("verification_status") == "verified":
        old_expiry = existing_history.get("expires_at")
        profile = _first(
            db.table("profiles").select("tier,subscription_expires,subscription_id")
            .eq("id", user_id).limit(1).execute()
        ) or {}
        profile_expiry = profile.get("subscription_expires")
        try:
            old_dt = datetime.fromisoformat(str(old_expiry).replace("Z", "+00:00")) if old_expiry else None
            new_dt = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
            profile_dt = datetime.fromisoformat(str(profile_expiry).replace("Z", "+00:00")) if profile_expiry else None
        except ValueError:
            old_dt = profile_dt = None
            new_dt = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
        needs_profile_sync = (
            profile.get("tier") != tier
            or profile.get("subscription_id") != subscription_id
            or profile_dt is None
            or profile_dt < new_dt
        )
        if needs_profile_sync:
            if not await upgrade_subscription(
                user_id, tier, days, expires_at=expires_at, subscription_id=subscription_id
            ):
                raise HTTPException(503, "SUBSCRIPTION_UPDATE_FAILED")
        if old_dt is None or old_dt < new_dt or existing_history.get("tier") != tier:
            db.table("purchase_history").update({
                "product_id": body.product_id,
                "tier": tier,
                "duration_days": days,
                "expires_at": expires_at,
                "verified_at": now.isoformat(),
            }).eq("token_hash", token_hash).eq("user_id", user_id).execute()
        db.table("purchase_token_claims").update({
            "status": "verified", "updated_at": now.isoformat(),
        }).eq("token_hash", token_hash).eq("user_id", user_id).execute()
        return {
            "success": True,
            "already_processed": True,
            "renewed": bool(old_dt is None or old_dt < new_dt),
            "tier": tier,
            "expires_at": expires_at,
        }

    claim = None
    try:
        claim = _first(db.table("purchase_token_claims").insert({
            "token_hash": token_hash,
            "user_id": user_id,
            "product_id": body.product_id,
            "status": "processing",
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
        }).select("token_hash,user_id,status").execute())
    except Exception:
        claim = _first(
            db.table("purchase_token_claims").select(
                "token_hash,user_id,status"
            ).eq("token_hash", token_hash).limit(1).execute()
        )
        if not claim:
            raise HTTPException(503, "PURCHASE_CLAIM_UNAVAILABLE")
        if claim.get("user_id") != user_id:
            raise HTTPException(409, "TOKEN_ALREADY_USED")
        claim_status = claim.get("status")
        if claim_status == "failed":
            claimed = _first(db.table("purchase_token_claims").update({
                "status": "processing", "updated_at": now.isoformat(),
            }).eq("token_hash", token_hash).eq("user_id", user_id).eq(
                "status", "failed"
            ).select("token_hash").execute())
            if not claimed:
                raise HTTPException(409, "PURCHASE_PROCESSING")
        elif claim_status not in ("processing", "verified"):
            raise HTTPException(409, "PURCHASE_CLAIM_CONFLICT")

    try:
        history_payload = {
            "product_id": body.product_id,
            "tier": tier,
            "duration_days": days,
            "expires_at": expires_at,
            "verified_at": now.isoformat(),
            "verification_status": "processing",
        }
        if existing_history:
            history_ready = _first(db.table("purchase_history").update(
                history_payload
            ).eq("token_hash", token_hash).eq("user_id", user_id).in_(
                "verification_status", ["failed", "processing"]
            ).select("id").execute())
        else:
            history_ready = _first(db.table("purchase_history").insert({
                **history_payload,
                "user_id": user_id,
                "token_hash": token_hash,
            }).select("id").execute())

        if not history_ready:
            db.table("purchase_token_claims").update({
                "status": "failed", "updated_at": now.isoformat(),
            }).eq("token_hash", token_hash).eq("user_id", user_id).eq(
                "status", "processing"
            ).execute()
            raise HTTPException(503, "PURCHASE_HISTORY_WRITE_FAILED")

        if not await upgrade_subscription(
            user_id, tier, days, expires_at=expires_at, subscription_id=subscription_id
        ):
            db.table("purchase_history").update({
                "verification_status": "failed",
            }).eq("token_hash", token_hash).eq("user_id", user_id).eq(
                "verification_status", "processing"
            ).execute()
            db.table("purchase_token_claims").update({
                "status": "failed", "updated_at": datetime.now(timezone.utc).isoformat(),
            }).eq("token_hash", token_hash).eq("user_id", user_id).eq(
                "status", "processing"
            ).execute()
            raise HTTPException(503, "SUBSCRIPTION_UPDATE_FAILED")

        history_verified = _first(db.table("purchase_history").update({
            "verification_status": "verified",
            "processed_at": datetime.now(timezone.utc).isoformat(),
            "verified_at": datetime.now(timezone.utc).isoformat(),
        }).eq("token_hash", token_hash).eq("user_id", user_id).eq(
            "verification_status", "processing"
        ).select("id").execute())
        if not history_verified:
            current = _first(db.table("purchase_history").select("id,verification_status")
                .eq("token_hash", token_hash).eq("user_id", user_id).limit(1).execute())
            if not current or current.get("verification_status") != "verified":
                raise HTTPException(503, "PURCHASE_AUDIT_PENDING")

        claim_verified = _first(db.table("purchase_token_claims").update({
            "status": "verified", "updated_at": datetime.now(timezone.utc).isoformat(),
        }).eq("token_hash", token_hash).eq("user_id", user_id).eq(
            "status", "processing"
        ).select("token_hash").execute())
        if not claim_verified:
            current_claim = _first(db.table("purchase_token_claims").select("status")
                .eq("token_hash", token_hash).eq("user_id", user_id).limit(1).execute())
            if not current_claim or current_claim.get("status") != "verified":
                raise HTTPException(503, "PURCHASE_CLAIM_AUDIT_PENDING")

        return {
            "success": True,
            "already_processed": False,
            "tier": tier,
            "duration_days": days,
            "expires_at": expires_at,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Purchase processing failed (%s)", type(exc).__name__)
        raise HTTPException(503, "PURCHASE_PROCESSING_FAILED") from exc


@router.get("/status")
async def get_status(user_id: str = Depends(get_current_user_id)):
    from app.domain.billing.subscription_service import get_user_subscription
    sub = await get_user_subscription(user_id)
    return {
        "tier": sub.get("tier", "free"),
        "plan_name": sub.get("plan", {}).get("name", "Free"),
        "expires_at": sub.get("expires_at"),
        "is_active": sub.get("is_active", False),
    }


@router.post("/upgrade-temporary")
async def upgrade_temporary(
    body: TemporaryUpgradeRequest,
    x_internal_key: Optional[str] = Header(None),
):
    if not _internal_ok(x_internal_key):
        raise HTTPException(403, "INTERNAL_ONLY")
    from app.domain.billing.subscription_service import upgrade_subscription
    if not await upgrade_subscription(body.user_id, body.tier, body.duration_days):
        raise HTTPException(500, "TEMP_UPGRADE_FAILED")
    return {"success": True, "tier": body.tier, "duration_days": body.duration_days}


@router.post("/restore")
async def restore_purchases(user_id: str = Depends(get_current_user_id)):
    db = get_db()
    if db is None:
        raise HTTPException(503, "PURCHASE_STORE_UNAVAILABLE")
    now = datetime.now(timezone.utc).isoformat()
    try:
        last = _first(db.table("purchase_history").select(
            "tier,expires_at,product_id,token_hash"
        ).eq("user_id", user_id).eq(
            "verification_status", "verified"
        ).gt("expires_at", now).order(
            "verified_at", desc=True
        ).limit(1).execute())
        if not last:
            return {"success": False, "tier": "free", "message": "No active verified purchases"}
        updated = _first(db.table("profiles").update({
            "tier": last["tier"],
            "subscription_expires": last["expires_at"],
            "subscription_id": "play_" + str(last["token_hash"])[:24],
        }).eq("id", user_id).select("id").execute())
        if not updated:
            raise HTTPException(503, "SUBSCRIPTION_RESTORE_FAILED")
        return {
            "success": True,
            "tier": last["tier"],
            "expires_at": last["expires_at"],
            "message": "Restored without extending the original expiry",
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Purchase restore failed (%s)", type(exc).__name__)
        raise HTTPException(503, "PURCHASE_STORE_UNAVAILABLE") from exc


@router.post("/cancel")
async def cancel_subscription(user_id: str = Depends(get_current_user_id)):
    # Subscription cancellation is performed by the platform store. Mutating only
    # our local auto_renew flag would falsely tell users that Google Play cancelled.
    raise HTTPException(409, "MANAGE_SUBSCRIPTION_IN_GOOGLE_PLAY")


@router.get("/plans")
async def get_plans():
    from app.domain.billing.subscription_service import SUBSCRIPTION_PLANS
    return {
        "plans": [
            {"tier": tier, "name": plan["name"], "price": plan["price"],
             "messages": plan["messages"], "features": plan["features"]}
            for tier, plan in SUBSCRIPTION_PLANS.items()
        ]
    }


@router.get("/revenue")
async def get_revenue(x_internal_key: Optional[str] = Header(None)):
    if not _internal_ok(x_internal_key):
        raise HTTPException(403, "INTERNAL_ONLY")
    from app.domain.billing.revenue_service import get_monthly_revenue, get_total_revenue
    return {"monthly": await get_monthly_revenue(), "total": await get_total_revenue(30)}


@router.get("/costs")
async def get_costs(x_internal_key: Optional[str] = Header(None)):
    if not _internal_ok(x_internal_key):
        raise HTTPException(403, "INTERNAL_ONLY")
    from app.domain.billing.cost_dashboard import get_cost_summary
    return await get_cost_summary(30)


@router.get("/health")
async def billing_health():
    """Expose non-secret billing readiness without weakening fail-closed checks."""
    from app.domain.billing.play_verifier import is_google_play_configured

    package_configured = bool(os.getenv("ANDROID_PACKAGE_NAME", "").strip())
    google_play_configured = is_google_play_configured()
    pubsub_audience_configured = bool(
        os.getenv("GOOGLE_PUBSUB_OIDC_AUDIENCE", "").strip()
    )
    pubsub_identity_configured = bool(
        os.getenv("GOOGLE_PUBSUB_OIDC_EMAIL", "").strip()
    )
    rtdn_oidc_configured = (
        pubsub_audience_configured and pubsub_identity_configured
    )
    return {
        "status": "healthy",
        "google_play_configured": google_play_configured,
        "package_configured": package_configured,
        "rtdn_oidc_configured": rtdn_oidc_configured,
        "purchase_verification_ready": (
            google_play_configured and package_configured
        ),
        "rtdn_ready": (
            google_play_configured and package_configured and rtdn_oidc_configured
        ),
    }
