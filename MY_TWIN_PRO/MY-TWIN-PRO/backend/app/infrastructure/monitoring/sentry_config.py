"""Sentry monitoring bootstrap for the MyTwin production API.

Use the SDK's supported automatic framework integrations rather than manually
constructing integrations whose constructor signatures vary between SDK
major versions. Sentry remains optional: monitoring failures never block API
startup, and no credentials or exception text are logged.
"""
from __future__ import annotations

import logging
import os

import sentry_sdk

logger = logging.getLogger("sentry_config")


def init_sentry() -> bool:
    """Initialize Sentry with stable SDK options; return False on failure."""
    dsn = os.getenv("SENTRY_DSN", "").strip()
    if not dsn:
        logger.warning("SENTRY_DSN is not configured; monitoring is disabled")
        return False

    environment = os.getenv("ENVIRONMENT", "production").strip() or "production"
    try:
        # FastAPI is auto-detected by the Sentry SDK. Avoid explicitly
        # constructing FastApiIntegration/AsyncioIntegration/LoggingIntegration:
        # the SDK version is intentionally allowed to evolve within its major
        # compatibility range, and integration constructors have changed.
        sentry_sdk.init(
            dsn=dsn,
            environment=environment,
            traces_sample_rate=0.3 if environment == "production" else 1.0,
            max_breadcrumbs=100,
            attach_stacktrace=True,
        )
        sentry_sdk.set_tag("version", os.getenv("APP_VERSION", "1.0.0"))
        sentry_sdk.set_tag(
            "railway_service", os.getenv("RAILWAY_SERVICE_NAME", "mytwin")
        )
        logger.info("Sentry initialized for environment=%s", environment)
        return True
    except Exception as exc:
        # Do not log exception text: provider errors may contain credential data.
        logger.error("Sentry initialization failed (%s)", type(exc).__name__)
        return False


def capture_exception(error: Exception, context: dict | None = None) -> None:
    """Capture an exception with optional non-sensitive context."""
    with sentry_sdk.push_scope() as scope:
        for key, value in (context or {}).items():
            scope.set_extra(key, value)
        sentry_sdk.capture_exception(error)


def capture_message(
    message: str, level: str = "info", context: dict | None = None
) -> None:
    """Capture a message with optional non-sensitive context."""
    with sentry_sdk.push_scope() as scope:
        for key, value in (context or {}).items():
            scope.set_extra(key, value)
        sentry_sdk.capture_message(message, level=level)


def set_user_info(
    user_id: str, tier: str = "free", extras: dict | None = None
) -> None:
    """Associate a pseudonymous user identifier and tier with Sentry."""
    sentry_sdk.set_user({"id": user_id, "tier": tier, **(extras or {})})


def clear_user() -> None:
    """Clear user context."""
    sentry_sdk.set_user(None)


logger.info("Sentry config module loaded")
