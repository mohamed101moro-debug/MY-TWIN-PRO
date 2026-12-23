"""Request-level guard for legacy endpoints that still accept client user IDs."""
from typing import Any, Set

from fastapi import Depends, HTTPException, Request

from app.api.dependencies.auth import get_current_user_id


def _collect_user_ids(value: Any, found: Set[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "user_id":
                if item is not None:
                    found.add(item if isinstance(item, str) else "__invalid_user_id_type__")
            else:
                _collect_user_ids(item, found)
    elif isinstance(value, list):
        for item in value:
            _collect_user_ids(item, found)


async def enforce_user_scope(
    request: Request,
    authenticated_user_id: str = Depends(get_current_user_id),
) -> str:
    requested_ids: Set[str] = set()

    path_user_id = request.path_params.get("user_id")
    if isinstance(path_user_id, str) and path_user_id:
        requested_ids.add(path_user_id)

    query_user_id = request.query_params.get("user_id")
    if query_user_id:
        requested_ids.add(query_user_id)

    if request.method in {"POST", "PUT", "PATCH"}:
        content_type = request.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                body = await request.json()
                _collect_user_ids(body, requested_ids)
            except Exception:
                raise HTTPException(status_code=400, detail="invalid_request_body")

    if any(requested_id != authenticated_user_id for requested_id in requested_ids):
        raise HTTPException(status_code=403, detail="user_scope_mismatch")

    return authenticated_user_id
