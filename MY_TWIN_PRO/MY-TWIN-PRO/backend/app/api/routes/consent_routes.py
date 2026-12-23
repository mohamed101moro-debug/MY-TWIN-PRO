"""Authenticated user control for device and personal-data consent."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from typing import Literal

from app.api.dependencies.auth import get_current_user_id
from app.security.consent_service import (
    consent_service, ConsentRequired, ConsentStoreUnavailable,
)

router = APIRouter(prefix="/api/consent", tags=["consent"])


class ConsentUpdate(BaseModel):
    scope: Literal["camera", "microphone", "screen", "location", "calendar", "activity"]
    granted: bool
    expires_in_days: int = Field(default=30, ge=1, le=30)


@router.get("")
async def list_user_consents(user_id: str = Depends(get_current_user_id)):
    try:
        return {"consents": await consent_service.list_consents(user_id)}
    except ConsentStoreUnavailable as exc:
        raise HTTPException(503, "CONSENT_STORE_UNAVAILABLE") from exc


@router.post("")
async def update_user_consent(
    request: ConsentUpdate,
    user_id: str = Depends(get_current_user_id),
):
    try:
        consent = await consent_service.set_consent(
            user_id, request.scope, request.granted, request.expires_in_days,
        )
        return {"status": "updated", "consent": consent}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ConsentStoreUnavailable as exc:
        raise HTTPException(503, "CONSENT_STORE_UNAVAILABLE") from exc
