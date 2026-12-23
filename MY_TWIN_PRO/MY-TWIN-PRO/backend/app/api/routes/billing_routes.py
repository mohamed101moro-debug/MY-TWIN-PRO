"""Google Play compatibility routes and authenticated RTDN reconciliation.

Pub/Sub pushes are accepted only after Google OIDC token verification. Purchase
entitlements are always reconciled against the Google Play Developer API.
"""
import base64
import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, HTTPException

from app.api.dependencies.auth import get_current_user_id
from app.api.routes import billing

logger = logging.getLogger("billing_rtdn")
router = APIRouter(prefix="/api/billing", tags=["billing-compat"])


def _first(result: Any) -> Optional[dict]:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


def _verify_google_id_token(token: str, audience: str) -> dict:
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token

    return id_token.verify_oauth2_token(token, Request(), audience=audience)


def _verify_pubsub_oidc(authorization: Optional[str]) -> dict:
    audience = os.getenv("GOOGLE_PUBSUB_OIDC_AUDIENCE", "").strip()
    expected_email = os.getenv("GOOGLE_PUBSUB_OIDC_EMAIL", "").strip().lower()
    if not audience or not expected_email:
        raise HTTPException(503, "GOOGLE_PUBSUB_OIDC_NOT_CONFIGURED")

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "PUBSUB_BEARER_TOKEN_REQUIRED")

    token = authorization[7:].strip()
    if not token:
        raise HTTPException(401, "PUBSUB_BEARER_TOKEN_REQUIRED")

    try:
        claims = _verify_google_id_token(token, audience)
    except Exception as exc:
        logger.warning("Pub/Sub OIDC verification failed (%s)", type(exc).__name__)
        raise HTTPException(401, "INVALID_PUBSUB_OIDC_TOKEN") from exc

    email = str(claims.get("email") or "").strip().lower()
    if email != expected_email or claims.get("email_verified") is not True:
        raise HTTPException(401, "UNAUTHORIZED_PUBSUB_PUSH_IDENTITY")
    return claims


def _decode_pubsub_event(payload: dict) -> dict:
    message = payload.get("message")
    encoded = message.get("data") if isinstance(message, dict) else None
    if not isinstance(encoded, str) or not encoded:
        raise HTTPException(400, "PUBSUB_MESSAGE_DATA_REQUIRED")
    try:
        decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
        event = json.loads(decoded)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(400, "INVALID_PUBSUB_MESSAGE_DATA") from exc
    if not isinstance(event, dict):
        raise HTTPException(400, "INVALID_PUBSUB_EVENT")
    return event


def _parse_expiry(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


async def purchase_verify(body: dict, uid: str = Depends(get_current_user_id)):
    product_id = str(body.get("sku") or body.get("product_id") or "").strip()
    purchase_token = str(body.get("token") or body.get("purchase_token") or "").strip()
    if not product_id or not purchase_token:
        raise HTTPException(422, "PURCHASE_FIELDS_REQUIRED")
    request = billing.PurchaseRequest(
        product_id=product_id,
        purchase_token=purchase_token,
    )
    return await billing.verify_purchase(request, user_id=uid)


@router.post("/purchase/verify")
async def purchase_verify_route(
    body: dict,
    uid: str = Depends(get_current_user_id),
):
    return await purchase_verify(body, uid)


async def rtdn(
    payload: Optional[dict] = None,
    authorization: Optional[str] = None,
):
    """Authenticate Pub/Sub, then reconcile the claimed token with Google Play."""
    _verify_pubsub_oidc(authorization)
    if not isinstance(payload, dict):
        raise HTTPException(400, "PUBSUB_PAYLOAD_REQUIRED")

    event = _decode_pubsub_event(payload)
    if event.get("testNotification") is not None:
        return {"received": True, "test_notification": True}

    expected_package = os.getenv("ANDROID_PACKAGE_NAME", "com.soulsync.mytwin")
    if event.get("packageName") != expected_package:
        logger.warning("Ignoring RTDN for a different Android package")
        return {"received": True, "ignored": "package_mismatch"}

    notification = event.get("subscriptionNotification")
    if not isinstance(notification, dict):
        # Other RTDN event families are not entitlement-bearing in this handler.
        return {"received": True, "ignored": "unsupported_notification"}

    product_id = str(notification.get("subscriptionId") or "").strip()
    purchase_token = str(notification.get("purchaseToken") or "").strip()
    if not product_id or not purchase_token:
        raise HTTPException(400, "SUBSCRIPTION_NOTIFICATION_FIELDS_REQUIRED")

    tier_info = billing.TIER_MAP.get(product_id)
    if not tier_info:
        logger.warning("Ignoring RTDN for an unknown subscription product")
        return {"received": True, "ignored": "unknown_product"}

    token_hash = hashlib.sha256(purchase_token.encode("utf-8")).hexdigest()
    db = billing.get_db()
    if db is None:
        raise HTTPException(503, "PURCHASE_STORE_UNAVAILABLE")

    try:
        claim = _first(
            db.table("purchase_token_claims").select(
                "token_hash,user_id,product_id,status"
            ).eq("token_hash", token_hash).limit(1).execute()
        )
    except Exception as exc:
        logger.warning("RTDN claim lookup failed (%s)", type(exc).__name__)
        raise HTTPException(503, "PURCHASE_STORE_UNAVAILABLE") from exc

    if not claim:
        # The client-side purchase verifier remains authoritative for first claim.
        return {"received": True, "status": "unclaimed"}
    if claim.get("product_id") != product_id:
        logger.error("RTDN product does not match the claimed purchase token")
        return {"received": True, "ignored": "claim_product_mismatch"}
    if claim.get("status") != "verified":
        # Retry later; the client purchase verification may still be in flight.
        raise HTTPException(503, "PURCHASE_CLAIM_NOT_VERIFIED")

    from app.domain.billing.play_verifier import get_subscription_state

    state = await get_subscription_state(product_id, purchase_token)
    if not state:
        raise HTTPException(503, "GOOGLE_PLAY_RECONCILIATION_UNAVAILABLE")

    user_id = str(claim["user_id"])
    expected_subscription_id = "play_" + token_hash[:24]
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    expiry = state["expires_at"]

    try:
        profile = _first(
            db.table("profiles").select(
                "tier,subscription_expires,subscription_id"
            ).eq("id", user_id).limit(1).execute()
        )
        if not profile:
            return {"received": True, "status": "profile_missing"}

        current_expiry = _parse_expiry(profile.get("subscription_expires"))
        store_expiry = _parse_expiry(expiry)
        owns_current_entitlement = profile.get("subscription_id") == expected_subscription_id
        should_sync_active = (
            owns_current_entitlement
            or current_expiry is None
            or (store_expiry is not None and current_expiry < store_expiry)
        )

        if state.get("valid"):
            if should_sync_active and (
                profile.get("tier") != tier_info["tier"]
                or current_expiry is None
                or (store_expiry is not None and current_expiry < store_expiry)
                or not owns_current_entitlement
            ):
                from app.domain.billing.subscription_service import upgrade_subscription

                if not await upgrade_subscription(
                    user_id,
                    tier_info["tier"],
                    tier_info["duration_days"],
                    expires_at=expiry,
                    subscription_id=expected_subscription_id,
                ):
                    raise HTTPException(503, "SUBSCRIPTION_RECONCILIATION_FAILED")

            if owns_current_entitlement or should_sync_active:
                db.table("profiles").update({
                    "auto_renew": bool(state.get("auto_renewing")),
                    "cancelled_at": None if state.get("auto_renewing") else now_iso,
                }).eq("id", user_id).eq(
                    "subscription_id", expected_subscription_id
                ).execute()

            db.table("purchase_history").update({
                "product_id": product_id,
                "tier": tier_info["tier"],
                "duration_days": tier_info["duration_days"],
                "expires_at": expiry,
                "verification_status": "verified",
                "verified_at": now_iso,
                "processed_at": now_iso,
            }).eq("token_hash", token_hash).eq("user_id", user_id).execute()
            db.table("purchase_token_claims").update({
                "status": "verified",
                "updated_at": now_iso,
            }).eq("token_hash", token_hash).eq("user_id", user_id).execute()
            return {
                "received": True,
                "status": "active",
                "tier": tier_info["tier"],
                "expires_at": expiry,
            }

        # Expiry/revocation only downgrades the profile if this token still owns
        # the currently active entitlement; older tokens cannot revoke newer plans.
        if owns_current_entitlement:
            db.table("profiles").update({
                "tier": "free",
                "auto_renew": False,
                "subscription_expires": expiry,
                "cancelled_at": now_iso,
            }).eq("id", user_id).eq(
                "subscription_id", expected_subscription_id
            ).execute()

        db.table("purchase_history").update({
            "expires_at": expiry,
            "verification_status": "verified",
            "verified_at": now_iso,
            "processed_at": now_iso,
        }).eq("token_hash", token_hash).eq("user_id", user_id).execute()
        db.table("purchase_token_claims").update({
            "status": "verified",
            "updated_at": now_iso,
        }).eq("token_hash", token_hash).eq("user_id", user_id).execute()
        return {"received": True, "status": "inactive", "expires_at": expiry}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("RTDN reconciliation failed (%s)", type(exc).__name__)
        raise HTTPException(503, "RTDN_RECONCILIATION_FAILED") from exc


@router.post("/rtdn")
async def rtdn_route(
    payload: dict,
    authorization: Optional[str] = Header(None),
):
    return await rtdn(payload, authorization=authorization)
