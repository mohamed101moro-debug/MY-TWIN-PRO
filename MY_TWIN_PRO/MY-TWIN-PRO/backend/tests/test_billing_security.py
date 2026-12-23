"""Subscription expiry and purchase replay regression tests."""
from datetime import datetime, timedelta, timezone
import base64
import json
import hashlib
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.api.routes import billing
from app.domain.billing import subscription_service


class FakeQuery:
    def __init__(self, data=None, filters=None, table_name=""):
        self.data = data
        self.filters = filters or []
        self.table_name = table_name
        self.update_values = None

    def select(self, *_args, **_kwargs): return self
    def eq(self, key, value):
        self.filters.append((key, value))
        return self
    def gt(self, key, value):
        self.filters.append((key, value))
        return self
    def order(self, *_args, **_kwargs): return self
    def limit(self, *_args, **_kwargs): return self
    def single(self): return self
    def update(self, values):
        self.update_values = values
        return self
    def execute(self):
        if self.update_values is not None:
            return SimpleNamespace(data=[{"id": "user-a"}])
        return SimpleNamespace(data=self.data)


class FakeDB:
    def __init__(self, query_factory):
        self.query_factory = query_factory
        self.calls = []
        self.queries = []
    def table(self, name):
        self.calls.append(name)
        query = self.query_factory(name)
        self.queries.append((name, query))
        return query


@pytest.mark.asyncio
async def test_expired_paid_subscription_effectively_becomes_free(monkeypatch):
    expired = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    db = FakeDB(lambda name: FakeQuery(
        data={"tier": "premium", "subscription_expires": expired, "subscription_id": "sub-1"},
        table_name=name,
    ))
    monkeypatch.setattr(subscription_service, "get_db", lambda: db)
    result = await subscription_service.get_user_subscription("user-a")
    assert result["tier"] == "free"
    assert result["stored_tier"] == "premium"
    assert result["is_active"] is False
    assert "profiles" in db.calls


@pytest.mark.asyncio
async def test_expired_cache_cannot_override_effective_free_tier(monkeypatch):
    from app.api.dependencies import auth
    async def expired_subscription(user_id):
        return {"tier": "free", "is_active": False}
    monkeypatch.setattr(subscription_service, "get_user_subscription", expired_subscription)
    monkeypatch.setattr(auth, "CACHE_AVAILABLE", False)
    assert await auth.get_user_tier("user-a") == "free"


@pytest.mark.asyncio
async def test_verified_purchase_token_replay_does_not_extend_subscription(monkeypatch):
    from app.domain.billing import play_verifier
    expiry = (datetime.now(timezone.utc) + timedelta(days=12)).isoformat()
    existing_purchase = {
        "id": "purchase-1",
        "user_id": "user-a",
        "tier": "plus",
        "product_id": "mytwin_plus_monthly",
        "expires_at": expiry,
        "verification_status": "verified",
    }
    existing_profile = {
        "id": "user-a",
        "tier": "plus",
        "subscription_expires": expiry,
        "subscription_id": "play_" + hashlib.sha256(b"purchase-token-123").hexdigest()[:24],
    }
    db = FakeDB(lambda name: FakeQuery(
        data=existing_profile if name == "profiles"
        else [existing_purchase] if name == "purchase_history"
        else [],
        table_name=name,
    ))
    monkeypatch.setattr(billing, "get_db", lambda: db)
    monkeypatch.setattr(
        play_verifier,
        "verify_subscription_details",
        AsyncMock(return_value={"valid": True, "expires_at": expiry}),
    )
    upgrade = AsyncMock(return_value=True)
    monkeypatch.setattr(subscription_service, "upgrade_subscription", upgrade)
    result = await billing.verify_purchase(
        billing.PurchaseRequest(product_id="mytwin_plus_monthly", purchase_token="purchase-token-123"),
        user_id="user-a",
    )
    assert result["already_processed"] is True
    assert result["expires_at"] == expiry
    upgrade.assert_not_awaited()


@pytest.mark.asyncio
async def test_restore_uses_original_expiry_without_extending(monkeypatch):
    expiry = (datetime.now(timezone.utc) + timedelta(days=9)).isoformat()
    db = FakeDB(lambda name: FakeQuery(
        data=[{"tier": "plus", "expires_at": expiry, "product_id": "mytwin_plus_monthly", "token_hash": "a" * 64}]
        if name == "purchase_history" else [{"id": "user-a"}],
        table_name=name,
    ))
    monkeypatch.setattr(billing, "get_db", lambda: db)
    upgrade = AsyncMock(return_value=True)
    monkeypatch.setattr(subscription_service, "upgrade_subscription", upgrade)
    result = await billing.restore_purchases("user-a")
    assert result["success"] is True
    assert result["expires_at"] == expiry
    assert "without extending" in result["message"]
    profile_update = next(query.update_values for name, query in db.queries if name == "profiles")
    assert profile_update["subscription_id"] == "play_" + ("a" * 24)
    upgrade.assert_not_awaited()

@pytest.mark.asyncio
async def test_economy_balance_uses_canonical_billing_readiness(monkeypatch):
    from app.api.routes import economy_routes

    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_JSON", "{}")
    monkeypatch.setattr(
        economy_routes,
        "_energy_snapshot",
        AsyncMock(return_value={
            "energy_state": {"energy": 0.5, "recommendation": "steady", "energy_tip": ""},
            "messages_remaining": 15,
        }),
    )
    monkeypatch.setattr(economy_routes, "_billing_ready", lambda: False)

    result = await economy_routes.economy_balance(uid="user-a", tier="free")

    assert result["billing_enabled"] is False



def test_pubsub_oidc_is_disabled_until_audience_and_identity_are_configured(monkeypatch):
    from fastapi import HTTPException
    from app.api.routes import billing_routes

    monkeypatch.delenv("GOOGLE_PUBSUB_OIDC_AUDIENCE", raising=False)
    monkeypatch.delenv("GOOGLE_PUBSUB_OIDC_EMAIL", raising=False)
    with pytest.raises(HTTPException) as exc:
        billing_routes._verify_pubsub_oidc("Bearer unsigned")
    assert exc.value.status_code == 503
    assert exc.value.detail == "GOOGLE_PUBSUB_OIDC_NOT_CONFIGURED"


def test_pubsub_oidc_rejects_wrong_service_account(monkeypatch):
    from fastapi import HTTPException
    from app.api.routes import billing_routes

    monkeypatch.setenv("GOOGLE_PUBSUB_OIDC_AUDIENCE", "https://api.example.test/rtdn")
    monkeypatch.setenv("GOOGLE_PUBSUB_OIDC_EMAIL", "pubsub-push@example.iam.gserviceaccount.com")
    monkeypatch.setattr(
        billing_routes,
        "_verify_google_id_token",
        lambda token, audience: {
            "email": "attacker@example.com",
            "email_verified": True,
            "aud": audience,
        },
    )
    with pytest.raises(HTTPException) as exc:
        billing_routes._verify_pubsub_oidc("Bearer signed-token")
    assert exc.value.status_code == 401
    assert exc.value.detail == "UNAUTHORIZED_PUBSUB_PUSH_IDENTITY"


@pytest.mark.asyncio
async def test_rtdn_test_notification_is_acknowledged_only_after_oidc(monkeypatch):
    from app.api.routes import billing_routes

    monkeypatch.setenv("GOOGLE_PUBSUB_OIDC_AUDIENCE", "https://api.example.test/rtdn")
    monkeypatch.setenv("GOOGLE_PUBSUB_OIDC_EMAIL", "pubsub-push@example.iam.gserviceaccount.com")
    monkeypatch.setattr(
        billing_routes,
        "_verify_google_id_token",
        lambda token, audience: {
            "email": "pubsub-push@example.iam.gserviceaccount.com",
            "email_verified": True,
            "aud": audience,
        },
    )
    encoded = base64.b64encode(
        json.dumps({"testNotification": {"version": "1.0"}}).encode("utf-8")
    ).decode("ascii")
    result = await billing_routes.rtdn(
        {"message": {"data": encoded}},
        authorization="Bearer signed-token",
    )
    assert result == {"received": True, "test_notification": True}


@pytest.mark.asyncio
async def test_play_state_keeps_expired_state_for_authoritative_rtdn(monkeypatch):
    from app.domain.billing import play_verifier

    class FakeRequest:
        def execute(self):
            return {
                "expiryTimeMillis": "1999000",
                "paymentState": 1,
                "autoRenewing": False,
                "orderId": "synthetic-order",
            }

    class FakeSubscriptions:
        def get(self, **_kwargs):
            return FakeRequest()

    class FakePurchases:
        def subscriptions(self):
            return FakeSubscriptions()

    class FakeClient:
        def purchases(self):
            return FakePurchases()

    monkeypatch.setenv("ANDROID_PACKAGE_NAME", "com.soulsync.mytwin")
    monkeypatch.setattr(play_verifier, "_get_client", lambda: FakeClient())
    monkeypatch.setattr(play_verifier.time, "time", lambda: 2000.0)

    state = await play_verifier.get_subscription_state(
        "mytwin_plus_monthly", "synthetic-purchase-token"
    )
    assert state is not None
    assert state["valid"] is False
    assert state["expiry_time_ms"] == 1999000
    assert await play_verifier.verify_subscription_details(
        "mytwin_plus_monthly", "synthetic-purchase-token"
    ) is None


@pytest.mark.asyncio
async def test_play_subscriptions_v2_canceled_plan_keeps_access_until_expiry(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.domain.billing import play_verifier

    expiry = (datetime.now(timezone.utc) + timedelta(days=20)).isoformat()
    class FakeRequest:
        def execute(self):
            return {
                "subscriptionState": "SUBSCRIPTION_STATE_CANCELED",
                "latestOrderId": "synthetic-v2-order",
                "acknowledgementState": "ACKNOWLEDGEMENT_STATE_ACKNOWLEDGED",
                "lineItems": [{
                    "productId": "mytwin_plus_monthly",
                    "expiryTime": expiry,
                    "autoRenewingPlan": {"autoRenewEnabled": False},
                }],
            }

    class FakeV2:
        def get(self, **_kwargs):
            return FakeRequest()

    class FakePurchases:
        def subscriptionsv2(self):
            return FakeV2()

    class FakeClient:
        def purchases(self):
            return FakePurchases()

    monkeypatch.setenv("ANDROID_PACKAGE_NAME", "com.soulsync.mytwin")
    monkeypatch.setattr(play_verifier, "_get_client", lambda: FakeClient())

    state = await play_verifier.get_subscription_state(
        "mytwin_plus_monthly", "synthetic-purchase-token"
    )
    assert state is not None
    assert state["valid"] is True
    assert state["auto_renewing"] is False
    assert state["subscription_state"] == "SUBSCRIPTION_STATE_CANCELED"


@pytest.mark.asyncio
async def test_expired_old_token_cannot_revoke_a_newer_profile_subscription(monkeypatch):
    from app.api.routes import billing_routes
    from app.domain.billing import play_verifier

    purchase_token = "synthetic-old-purchase-token"
    token_hash = __import__("hashlib").sha256(purchase_token.encode()).hexdigest()
    expired = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    newer_expiry = (datetime.now(timezone.utc) + timedelta(days=60)).isoformat()
    claim = {
        "token_hash": token_hash,
        "user_id": "user-a",
        "product_id": "mytwin_plus_monthly",
        "status": "verified",
    }
    profile = {
        "tier": "premium",
        "subscription_expires": newer_expiry,
        "subscription_id": "play_newer-token-hash",
    }
    db = FakeDB(lambda name: FakeQuery(
        data=[claim] if name == "purchase_token_claims"
        else profile if name == "profiles"
        else [],
        table_name=name,
    ))
    monkeypatch.setattr(billing, "get_db", lambda: db)
    monkeypatch.setenv("GOOGLE_PUBSUB_OIDC_AUDIENCE", "https://api.example.test/rtdn")
    monkeypatch.setenv("GOOGLE_PUBSUB_OIDC_EMAIL", "pubsub-push@example.iam.gserviceaccount.com")
    monkeypatch.setenv("ANDROID_PACKAGE_NAME", "com.soulsync.mytwin")
    monkeypatch.setattr(
        billing_routes,
        "_verify_google_id_token",
        lambda token, audience: {
            "email": "pubsub-push@example.iam.gserviceaccount.com",
            "email_verified": True,
        },
    )
    monkeypatch.setattr(
        play_verifier,
        "get_subscription_state",
        AsyncMock(return_value={"valid": False, "expires_at": expired}),
    )
    encoded = base64.b64encode(json.dumps({
        "packageName": "com.soulsync.mytwin",
        "subscriptionNotification": {
            "subscriptionId": "mytwin_plus_monthly",
            "purchaseToken": purchase_token,
            "notificationType": 13,
        },
    }).encode("utf-8")).decode("ascii")

    result = await billing_routes.rtdn(
        {"message": {"data": encoded}},
        authorization="Bearer signed-token",
    )

    assert result["status"] == "inactive"
    assert not any(
        name == "profiles" and query.update_values is not None
        for name, query in db.queries
    )


@pytest.mark.asyncio
async def test_billing_health_reports_purchase_and_rtdn_readiness_separately(monkeypatch):
    from app.api.routes import billing
    from app.domain.billing import play_verifier

    monkeypatch.setattr(play_verifier, "is_google_play_configured", lambda: True)
    monkeypatch.setenv("ANDROID_PACKAGE_NAME", "com.soulsync.mytwin")
    monkeypatch.delenv("GOOGLE_PUBSUB_OIDC_AUDIENCE", raising=False)
    monkeypatch.delenv("GOOGLE_PUBSUB_OIDC_EMAIL", raising=False)

    result = await billing.billing_health()

    assert result["google_play_configured"] is True
    assert result["package_configured"] is True
    assert result["purchase_verification_ready"] is True
    assert result["rtdn_oidc_configured"] is False
    assert result["rtdn_ready"] is False



def test_google_play_client_fails_closed_without_service_account(monkeypatch):
    from app.domain.billing import play_verifier

    monkeypatch.setattr(play_verifier, "_client", None)
    monkeypatch.delenv("GOOGLE_SERVICE_ACCOUNT_JSON", raising=False)
    assert play_verifier._get_client() is None
