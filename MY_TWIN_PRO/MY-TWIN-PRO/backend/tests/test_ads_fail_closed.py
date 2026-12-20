"""Ad reward security stays closed until provider SSV is verified."""
import pytest
from fastapi import HTTPException

from app.api.routes import ads


@pytest.mark.asyncio
async def test_ads_status_does_not_advertise_unconfigured_inventory():
    result = await ads.status(user_id="test-user", tier="free")
    assert result["ads_available"] is False
    assert result["can_watch"] is False
    assert result["remaining_today"] == 0


@pytest.mark.asyncio
async def test_reward_endpoint_never_trusts_client_ad_callback():
    request = ads.AdRewardRequest(ad_type="energy", ad_platform="admob")
    with pytest.raises(HTTPException) as error:
        await ads.claim_reward(request, user_id="test-user", tier="free")
    assert error.value.status_code == 503
    assert error.value.detail == "AD_REWARD_VERIFICATION_NOT_CONFIGURED"


@pytest.mark.asyncio
async def test_domain_ad_service_cannot_grant_unverified_reward(monkeypatch):
    from app.domain.billing import ad_service

    def forbidden_database_access():
        raise AssertionError("unverified ad rewards must not access or mutate the database")

    monkeypatch.setattr(ad_service, "get_db", forbidden_database_access)
    result = await ad_service.claim_ad_reward("test-user")
    assert result["success"] is False
    assert result["code"] == "AD_REWARD_VERIFICATION_NOT_CONFIGURED"

    status = await ad_service.get_ad_status("test-user")
    assert status["ads_available"] is False
    assert status["can_watch_more"] is False
