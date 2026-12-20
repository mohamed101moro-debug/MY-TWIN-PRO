"""Rate limiting keyed by verified user identity or the direct peer address."""
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from fastapi import Request
from starlette.responses import JSONResponse
import os


def _client_key(request: Request) -> str:
    """Prefer a signature-verified JWT subject; never trust caller-supplied XFF."""
    authorization = request.headers.get("authorization", "")
    if authorization.startswith("Bearer "):
        try:
            from app.core.security import decode_access_token, extract_user_id
            payload = decode_access_token(authorization[7:].strip())
            user_id = extract_user_id(payload) if payload else None
            if isinstance(user_id, str) and user_id:
                return f"user:{user_id}"
        except Exception:
            # Invalid tokens fall back to the transport peer, not an untrusted claim.
            pass

    peer = request.client.host if request.client else "unknown"
    return f"ip:{peer}"


RATE_LIMIT_STORAGE_URI = os.getenv("RATE_LIMIT_STORAGE_URI") or os.getenv("REDIS_URL")
RATE_LIMIT_STORAGE_MODE = "shared" if RATE_LIMIT_STORAGE_URI else "process_local"
limiter = Limiter(
    key_func=_client_key,
    default_limits=["60/minute"],
    storage_uri=RATE_LIMIT_STORAGE_URI or "memory://",
)


def get_tier_limit(tier: str) -> str:
    return {
        "free": "20/minute",
        "plus": "60/minute",
        "premium": "120/minute",
        "pro": "240/minute",
        "yearly": "480/minute",
    }.get(tier, "30/minute")


async def _graceful_429(request: Request, exc: RateLimitExceeded):
    return JSONResponse(status_code=429, content={
        "error": {
            "code": "RATE_LIMITED",
            "message": "لحظة هدوء قصيرة. أنا هنا عندما تعود.",
        }
    })


def setup_rate_limiting(app) -> None:
    app.state.limiter = limiter
    app.add_middleware(SlowAPIMiddleware)
    app.add_exception_handler(RateLimitExceeded, _graceful_429)
