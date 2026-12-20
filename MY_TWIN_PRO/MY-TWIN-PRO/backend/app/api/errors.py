"""Safe error envelopes for capability routes."""
import logging
from fastapi import HTTPException


def capability_failure(logger: logging.Logger, capability: str) -> HTTPException:
    """Log full diagnostics server-side; expose only a stable non-sensitive code."""
    logger.exception("Capability %s execution failed", capability)
    return HTTPException(
        status_code=503,
        detail={"code": "capability_unavailable", "capability": capability},
    )
