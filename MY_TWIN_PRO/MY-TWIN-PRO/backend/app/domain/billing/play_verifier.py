"""Google Play Developer API verification. Fail closed and return the store expiry."""
import os
import json
import time
import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional, Dict, Any

logger = logging.getLogger("play_verifier")
_client = None


def _get_client():
    global _client
    if _client is not None:
        return _client
    raw = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    if not raw:
        logger.error("GOOGLE_SERVICE_ACCOUNT_JSON not set")
        return None
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        info = json.loads(raw)
        if not info.get("client_email") or not info.get("private_key"):
            raise ValueError("service account JSON missing required fields")
        creds = service_account.Credentials.from_service_account_info(
            info,
            scopes=["https://www.googleapis.com/auth/androidpublisher"],
        )
        _client = build("androidpublisher", "v3", credentials=creds, cache_discovery=False)
        return _client
    except Exception as exc:
        logger.error("Play client initialization failed (%s)", type(exc).__name__)
        return None


async def get_subscription_state(product_id: str, purchase_token: str) -> Optional[Dict[str, Any]]:
    """Return authoritative Play state, including expired subscriptions for RTDN."""
    package = os.getenv("ANDROID_PACKAGE_NAME", "com.soulsync.mytwin")
    client = _get_client()
    if not client:
        return None
    try:
        response = await asyncio.to_thread(
            client.purchases().subscriptions()
            .get(packageName=package, subscriptionId=product_id, token=purchase_token)
            .execute
        )
        expiry_ms = int(response.get("expiryTimeMillis", 0) or 0)
        if expiry_ms <= 0:
            return None
        now_ms = int(time.time() * 1000)
        payment_state = response.get("paymentState")
        expires_at = datetime.fromtimestamp(
            expiry_ms / 1000, tz=timezone.utc
        ).isoformat()
        return {
            "valid": expiry_ms > now_ms and payment_state != 0,
            "expires_at": expires_at,
            "expiry_time_ms": expiry_ms,
            "order_id": response.get("orderId"),
            "auto_renewing": bool(response.get("autoRenewing", False)),
            "acknowledgement_state": response.get("acknowledgementState"),
            "payment_state": payment_state,
            "cancel_reason": response.get("cancelReason"),
            "user_cancellation_time_millis": response.get("userCancellationTimeMillis"),
        }
    except Exception as exc:
        logger.warning("Play subscription state lookup failed (%s)", type(exc).__name__)
        return None


async def verify_subscription_details(product_id: str, purchase_token: str) -> Optional[Dict[str, Any]]:
    """Return only currently entitled subscriptions for purchase/restore."""
    state = await get_subscription_state(product_id, purchase_token)
    if not state or not state.get("valid"):
        return None
    return state

async def verify_subscription(product_id: str, purchase_token: str) -> bool:
    return await verify_subscription_details(product_id, purchase_token) is not None


def is_google_play_configured() -> bool:
    """Validate service-account JSON and build the publisher client once."""
    return _get_client() is not None
