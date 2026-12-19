import pytest
from fastapi import HTTPException

from app.api.dependencies.auth import get_current_user, get_current_user_id


@pytest.mark.asyncio
async def test_user_id_dependency_returns_401_when_authorization_is_missing():
    with pytest.raises(HTTPException) as error:
        await get_current_user_id(None)
    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_user_context_dependency_returns_401_when_authorization_is_missing():
    with pytest.raises(HTTPException) as error:
        await get_current_user(None)
    assert error.value.status_code == 401
