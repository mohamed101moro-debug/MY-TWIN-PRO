"""Compatibility endpoints for clients still using the legacy billing paths.

All purchase decisions delegate to the canonical server-side Google Play verifier.
Real-time developer notifications remain disabled until signature verification is
implemented; the endpoint fails closed rather than accepting unsigned events.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies.auth import get_current_user_id
from app.api.routes import billing

router = APIRouter(prefix="/api/billing", tags=["billing-compat"])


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


async def rtdn(payload: Optional[dict] = None):
    """Google Play RTDN is intentionally disabled until Pub/Sub auth is verified."""
    raise HTTPException(501, "GOOGLE_PLAY_RTDN_NOT_CONFIGURED")


@router.post("/rtdn")
async def rtdn_route(payload: Optional[dict] = None):
    return await rtdn(payload)
