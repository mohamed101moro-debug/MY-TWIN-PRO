from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.dependencies import auth


@pytest.mark.asyncio
async def test_supabase_auth_preserves_inactive_profile_forbidden_status(monkeypatch):
    class FakeAuth:
        def get_user(self, token):
            return SimpleNamespace(user=SimpleNamespace(id="00000000-0000-0000-0000-000000000001"))

    fake_db = SimpleNamespace(auth=FakeAuth())
    monkeypatch.setattr(auth, "SECURITY_AVAILABLE", False)
    monkeypatch.setattr("app.infrastructure.database.supabase_client.get_db", lambda: fake_db)

    async def reject_profile(_user_id):
        raise HTTPException(status_code=403, detail="inactive_profile")

    monkeypatch.setattr(auth, "_require_active_profile", reject_profile)
    with pytest.raises(HTTPException) as caught:
        await auth.get_current_user_id("Bearer test-token")
    assert caught.value.status_code == 403
    assert caught.value.detail == "inactive_profile"


@pytest.mark.asyncio
async def test_local_auth_preserves_inactive_profile_forbidden_status(monkeypatch):
    monkeypatch.setattr(auth, "SECURITY_AVAILABLE", True)
    monkeypatch.setattr(auth, "decode_access_token", lambda _token: {"sub": "user-1"})
    monkeypatch.setattr(auth, "extract_user_id", lambda payload: payload["sub"])

    async def reject_profile(_user_id):
        raise HTTPException(status_code=403, detail="inactive_profile")

    monkeypatch.setattr(auth, "_require_active_profile", reject_profile)
    with pytest.raises(HTTPException) as caught:
        await auth.get_current_user_id("Bearer test-token")
    assert caught.value.status_code == 403
    assert caught.value.detail == "inactive_profile"
