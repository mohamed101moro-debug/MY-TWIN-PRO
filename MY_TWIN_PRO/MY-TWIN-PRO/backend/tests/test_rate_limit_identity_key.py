from types import SimpleNamespace

from app.api.dependencies import rate_limit


def request(headers=None, host="203.0.113.7"):
    return SimpleNamespace(
        headers=headers or {},
        client=SimpleNamespace(host=host),
    )


def test_rate_limit_ignores_spoofed_forwarded_for_without_verified_jwt():
    result = rate_limit._client_key(request({
        "x-forwarded-for": "198.51.100.99",
    }))
    assert result == "ip:203.0.113.7"


def test_rate_limit_uses_verified_jwt_subject_not_forwarded_for(monkeypatch):
    from app.core import security

    monkeypatch.setattr(security, "decode_access_token", lambda token: {"sub": "owner-uuid"})
    monkeypatch.setattr(security, "extract_user_id", lambda payload: payload["sub"])

    result = rate_limit._client_key(request({
        "authorization": "Bearer verified-token",
        "x-forwarded-for": "198.51.100.99",
    }))
    assert result == "user:owner-uuid"


def test_invalid_jwt_falls_back_to_direct_peer(monkeypatch):
    from app.core import security

    monkeypatch.setattr(security, "decode_access_token", lambda token: None)
    monkeypatch.setattr(security, "extract_user_id", lambda payload: None)

    result = rate_limit._client_key(request({
        "authorization": "Bearer invalid-token",
        "x-forwarded-for": "198.51.100.99",
    }))
    assert result == "ip:203.0.113.7"
