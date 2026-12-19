"""Explicit sensor-consent enforcement tests."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.security.consent_service import consent_service, ConsentRequired


@pytest.mark.asyncio
async def test_missing_and_expired_consent_are_denied(monkeypatch):
    async def missing(user_id, scope):
        return None
    monkeypatch.setattr(consent_service, "get_consent", missing)
    with pytest.raises(ConsentRequired):
        await consent_service.require_consent("user-a", "camera")

    async def expired(user_id, scope):
        return {
            "granted": True,
            "expires_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        }
    monkeypatch.setattr(consent_service, "get_consent", expired)
    with pytest.raises(ConsentRequired):
        await consent_service.require_consent("user-a", "microphone")


@pytest.mark.asyncio
async def test_stt_denies_transcription_without_microphone_consent(monkeypatch):
    from app.api.routes import stt_routes

    async def deny(user_id, scope):
        raise ConsentRequired("microphone_consent_required")

    monkeypatch.setattr(consent_service, "require_consent", deny)
    request = stt_routes.STTRequest(audio_base64="A" * 20, language="ar")
    with pytest.raises(HTTPException) as error:
        await stt_routes.transcribe_audio(request, tier="free", user_id="user-a")
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_vision_denies_camera_processing_without_consent(monkeypatch):
    from app.api.routes import vision_routes

    async def allow_tier(*args, **kwargs):
        return None

    async def deny(user_id, scope):
        raise ConsentRequired("camera_consent_required")

    monkeypatch.setattr(vision_routes, "assert_feature", allow_tier)
    monkeypatch.setattr(vision_routes, "_gw_db", lambda: None)
    monkeypatch.setattr(consent_service, "require_consent", deny)
    request = vision_routes.VisionRequest(image_base64="A" * 120)
    with pytest.raises(HTTPException) as error:
        await vision_routes.describe(request, user_id="user-a")
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_perception_snapshot_requires_consent_for_face_data(monkeypatch):
    from app.api.routes import perception_snapshot

    async def deny(user_id, scope):
        raise ConsentRequired("camera_consent_required")

    monkeypatch.setattr(consent_service, "require_consent", deny)
    body = perception_snapshot.SnapshotBody(face_detected=True)
    with pytest.raises(HTTPException) as error:
        await perception_snapshot.snapshot(body, user_id="user-a")
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_perception_snapshot_does_not_assume_microphone_use(monkeypatch):
    import sys
    from types import SimpleNamespace
    from app.api.routes import perception_snapshot

    requested_scopes = []

    async def record_consent(user_id, scope):
        requested_scopes.append(scope)
        return {"scope": scope, "granted": True}

    class InternalState:
        async def update_field(self, user_id, field, value):
            assert user_id == "user-a"
            assert field == "last_perception"

    monkeypatch.setattr(consent_service, "require_consent", record_consent)
    monkeypatch.setitem(
        sys.modules,
        "app.twin_state.internal_state",
        SimpleNamespace(twin_internal_state=InternalState()),
    )

    body = perception_snapshot.SnapshotBody()
    assert body.audio_level is None
    result = await perception_snapshot.snapshot(body, user_id="user-a")

    assert result["status"] == "ok"
    assert "microphone" not in requested_scopes


@pytest.mark.asyncio
async def test_perception_snapshot_requires_microphone_consent_only_when_audio_is_supplied(monkeypatch):
    from app.api.routes import perception_snapshot

    async def deny(user_id, scope):
        assert scope == "microphone"
        raise ConsentRequired("microphone_consent_required")

    monkeypatch.setattr(consent_service, "require_consent", deny)
    body = perception_snapshot.SnapshotBody(audio_level=0.25)
    with pytest.raises(HTTPException) as error:
        await perception_snapshot.snapshot(body, user_id="user-a")
    assert error.value.status_code == 403


def test_perception_snapshot_requires_coordinate_pair():
    from app.api.routes import perception_snapshot

    body = perception_snapshot.SnapshotBody(latitude=30.0)
    with pytest.raises(HTTPException) as error:
        import asyncio
        asyncio.run(perception_snapshot.snapshot(body, user_id="user-a"))
    assert error.value.status_code == 422
