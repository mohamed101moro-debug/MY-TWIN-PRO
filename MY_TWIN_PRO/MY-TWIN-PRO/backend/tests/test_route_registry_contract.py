from fastapi.routing import APIRoute

from app.api.routes import api_router


def _normalize(path: str) -> str:
    normalized = path.rstrip("/")
    return normalized or "/"


def test_api_router_has_no_duplicate_method_path_pairs():
    seen = {}
    duplicates = []
    for route in api_router.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods or set():
            key = (method.upper(), _normalize(route.path))
            if key in seen:
                duplicates.append((key, seen[key], route.name))
            else:
                seen[key] = route.name
    assert not duplicates, f"Duplicate API routes detected: {duplicates}"


def test_core_mobile_api_contract_is_registered():
    registered = {
        (method.upper(), _normalize(route.path))
        for route in api_router.routes
        if isinstance(route, APIRoute)
        for method in (route.methods or set())
    }
    required = {
        ("POST", "/api/auth/refresh"),
        ("GET", "/api/billing/health"),
        ("POST", "/api/billing/verify"),
        ("GET", "/api/economy/balance"),
        ("GET", "/api/economy/energy/status"),
        ("POST", "/api/economy/rest"),
        ("POST", "/api/files"),
        ("GET", "/api/files"),
        ("GET", "/api/twin/state"),
        ("GET", "/api/goals"),
        ("GET", "/api/relationship/health"),
        ("GET", "/api/relationship/state"),
        ("GET", "/api/relationship/attachment"),
        ("GET", "/api/relationship/journey"),
        ("GET", "/api/self/narrative"),
    }
    missing = sorted(required - registered)
    assert not missing, f"Required mobile API routes are missing: {missing}"
