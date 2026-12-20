"""Google Play Developer API verification. Fail closed and return store-owned state."""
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
        _client = build(
            "androidpublisher", "v3", credentials=creds, cache_discovery=False
        )
        return _client
    except Exception as exc:
        logger.error("Play client initialization failed (%s)", type(exc).__name__)
        return None


def _parse_store_time(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _state_from_v2(response: dict, product_id: str) -> Optional[Dict[str, Any]]:
    line_items = response.get("lineItems") or []
    matching = [
        item for item in line_items
        if isinstance(item, dict) and item.get("productId") == product_id
    ]
    if not matching:
        return None

    parsed_items = []
    for item in matching:
        expiry = _parse_store_time(item.get("expiryTime"))
        if expiry:
            parsed_items.append((expiry, item))
    if not parsed_items:
        return None

    expiry_dt, line_item = max(parsed_items, key=lambda item: item[0])
    expiry_ms = int(expiry_dt.timestamp() * 1000)
    state = str(response.get("subscriptionState") or "")
    # Canceled subscriptions retain entitlement until their store expiry.
    entitled_states = {
        "SUBSCRIPTION_STATE_ACTIVE",
        "SUBSCRIPTION_STATE_IN_GRACE_PERIOD",
        "SUBSCRIPTION_STATE_CANCELED",
    }
    auto_renewing = bool(
        (line_item.get("autoRenewingPlan") or {}).get("autoRenewEnabled", False)
    )
    canceled_context = response.get("canceledStateContext") or {}
    return {
        "valid": state in entitled_states and expiry_dt > datetime.now(timezone.utc),
        "expires_at": expiry_dt.astimezone(timezone.utc).isoformat(),
        "expiry_time_ms": expiry_ms,
        "order_id": response.get("latestOrderId"),
        "auto_renewing": auto_renewing,
        "acknowledgement_state": response.get("acknowledgementState"),
        "payment_state": state,
        "cancel_reason": canceled_context,
        "user_cancellation_time_millis": None,
        "subscription_state": state,
    }


async def _get_v2_subscription_state(client, package: str, product_id: str, token: str):
    purchases = client.purchases()
    subscriptions_v2 = getattr(purchases, "subscriptionsv2", None)
    if not callable(subscriptions_v2):
        return None
    response = await asyncio.to_thread(
        subscriptions_v2().get(packageName=package, token=token).execute
    )
    if not isinstance(response, dict):
        return None
    return _state_from_v2(response, product_id)


async def _get_legacy_subscription_state(client, package: str, product_id: str, token: str):
    response = await asyncio.to_thread(
        client.purchases().subscriptions()
        .get(packageName=package, subscriptionId=product_id, token=token)
        .execute
    )
    expiry_ms = int(response.get("expiryTimeMillis", 0) or 0)
    if expiry_ms <= 0:
        return None
    expiry_dt = datetime.fromtimestamp(expiry_ms / 1000, tz=timezone.utc)
    payment_state = response.get("paymentState")
    return {
        "valid": expiry_dt > datetime.now(timezone.utc) and payment_state != 0,
        "expires_at": expiry_dt.isoformat(),
        "expiry_time_ms": expiry_ms,
        "order_id": response.get("orderId"),
        "auto_renewing": bool(response.get("autoRenewing", False)),
        "acknowledgement_state": response.get("acknowledgementState"),
        "payment_state": payment_state,
        "cancel_reason": response.get("cancelReason"),
        "user_cancellation_time_millis": response.get("userCancellationTimeMillis"),
        "subscription_state": None,
    }


async def get_subscription_state(
    product_id: str, purchase_token: str
) -> Optional[Dict[str, Any]]:
    """Return authoritative Play state, including expired subscriptions for RTDN.

    Prefer subscriptionsv2. Fall back to the legacy subscriptions.get endpoint
    only when the v2 endpoint is unavailable or errors; both paths verify with
    the Play Developer API and never trust notification payload fields.
    """
    package = os.getenv("ANDROID_PACKAGE_NAME", "com.soulsync.mytwin")
    client = _get_client()
    if not client:
        return None

    try:
        try:
            state = await _get_v2_subscription_state(
                client, package, product_id, purchase_token
            )
            if state is not None:
                return state
        except Exception as exc:
            logger.warning(
                "Play subscriptionsv2 lookup unavailable (%s); trying legacy verifier",
                type(exc).__name__,
            )

        return await _get_legacy_subscription_state(
            client, package, product_id, purchase_token
        )
    except Exception as exc:
        logger.warning("Play subscription state lookup failed (%s)", type(exc).__name__)
        return None


async def verify_subscription_details(
    product_id: str, purchase_token: str
) -> Optional[Dict[str, Any]]:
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
