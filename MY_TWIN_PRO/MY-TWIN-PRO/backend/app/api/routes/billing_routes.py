"""Billing Routes — تحقق خادمي من Google + دورة حياة الاشتراك (RTDN)."""
import os, json, logging, time, base64, asyncio
from urllib import request as urlreq
from fastapi import APIRouter, Depends, HTTPException, Request
from app.infrastructure.database.supabase_client import get_db
try:
    from app.api.dependencies.auth import get_current_user_id
except Exception:
    from app.api.dependencies.auth import get_user_id as get_current_user_id
logger = logging.getLogger("billing_routes")
router = APIRouter(prefix="/api", tags=["billing"])
PACKAGE = "com.soulsync.mytwin"
def _creds():
    raw = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    if not raw: return None
    try: return json.loads(raw)
    except Exception: return None
def _http_json(url, data=None, headers=None):
    req = urlreq.Request(url, data=(json.dumps(data).encode() if data else None), headers=headers or {}, method='POST' if data else 'GET')
    with urlreq.urlopen(req, timeout=20) as r: return json.loads(r.read().decode())
def _sa_token(creds):
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        now = int(time.time())
        h = base64.urlsafe_b64encode(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()).rstrip(b"=").decode()
        c = base64.urlsafe_b64encode(json.dumps({"iss": creds["client_email"], "scope": "https://www.googleapis.com/auth/androidpublisher", "aud": creds["token_uri"], "iat": now, "exp": now + 3600}).encode()).rstrip(b"=").decode()
        key = serialization.load_pem_private_key(creds["private_key"].encode(), password=None)
        sig = key.sign(f"{h}.{c}".encode(), padding.PKCS1v15(), hashes.SHA256())
        jwt = f"{h}.{c}." + base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
        return _http_json(creds["token_uri"], {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": jwt}).get("access_token")
    except Exception as e:
        logger.warning(f"sa token failed: {e}"); return None
def _verify_google(product: str, token: str):
    creds = _creds()
    if not creds: return None
    tok = _sa_token(creds)
    if not tok: return None
    try:
        url = f"https://androidpublisher.googleapis.com/androidpublisher/v3/applications/{PACKAGE}/purchases/subscriptions/{product}/tokens/{token}"
        d = _http_json(url, headers={"Authorization": f"Bearer {tok}"})
        return bool(d.get("expiryTimeMillis")) and d.get("paymentState") in (0, 1, 2)
    except Exception as e:
        logger.warning(f"verify failed: {e}"); return None
@router.post("/economy/purchase/verify")
async def purchase_verify(body: dict, uid: str = Depends(get_current_user_id)):
    sku = str(body.get("sku") or "")
    token = str(body.get("token") or "")
    if not sku or not token or token.startswith("sandbox"):
        raise HTTPException(402, "PURCHASE_NOT_VERIFIED")
    # Reuse the single canonical verifier; client-supplied tier is never trusted.
    from app.api.routes.billing import PurchaseRequest, verify_purchase
    return await verify_purchase(
        PurchaseRequest(product_id=sku, purchase_token=token),
        uid,
    )


@router.post("/billing/rtdn")
async def rtdn(request: Request):
    # Disabled until Pub/Sub OIDC verification and token-to-purchase reconciliation
    # are configured. Unauthenticated push payloads must never change account tiers.
    raise HTTPException(501, "RTDN_HANDLER_NOT_CONFIGURED")


logger.info("✅ Billing Routes ready (verify + RTDN)")
