import asyncio
import types

import pytest

from app.core import capability_lifecycle as lifecycle


@pytest.mark.asyncio
async def test_required_capability_initialization_records_success(monkeypatch):
    class Plugin:
        is_initialized = True

        async def initialize(self, ai_gateway, memory_client):
            assert ai_gateway is gateway
            assert memory_client is memory
            return True

    gateway = types.SimpleNamespace()
    memory = object()
    plugin = Plugin()
    monkeypatch.setattr(lifecycle, "REQUIRED_CAPABILITIES", {
        "study": ("fake.study", "plugin"),
    })
    monkeypatch.setattr(
        lifecycle.importlib,
        "import_module",
        lambda _name: types.SimpleNamespace(plugin=plugin),
    )

    result = await lifecycle.initialize_required_capabilities(gateway, memory)
    assert result == {"study": {"ready": True, "state": "ready"}}
    assert lifecycle.capability_readiness(result)["ready"] is True


@pytest.mark.asyncio
async def test_required_capability_failure_is_not_marked_ready(monkeypatch):
    class Plugin:
        async def initialize(self, *_args):
            return False

    monkeypatch.setattr(lifecycle, "REQUIRED_CAPABILITIES", {
        "study": ("fake.study", "plugin"),
    })
    monkeypatch.setattr(
        lifecycle.importlib,
        "import_module",
        lambda _name: types.SimpleNamespace(plugin=Plugin()),
    )

    result = await lifecycle.initialize_required_capabilities(object(), object())
    assert result["study"]["ready"] is False
    assert result["study"]["state"] == "failed"
    assert lifecycle.capability_readiness(result)["failed"] == ["study"]


def test_readiness_fails_closed_when_any_required_capability_is_missing(monkeypatch):
    import main
    from types import SimpleNamespace
    app, ready = main.app, main.ready
    monkeypatch.setattr(main, "config", SimpleNamespace(
        SUPABASE_URL="", SUPABASE_SERVICE_KEY="", EXPO_PUBLIC_API_URL=""
    ))
    app.state.capability_status = {}

    response = asyncio.run(ready())
    payload = response.body.decode("utf-8")
    assert response.status_code == 503
    assert '"capabilities_initialized":false' in payload
    assert '"ready":false' in payload


def test_route_registry_requires_all_nine_capability_prefixes():
    routes = [
        types.SimpleNamespace(path=prefix + "/health")
        for prefix in lifecycle.REQUIRED_ROUTE_PREFIXES.values()
    ]
    result = lifecycle.route_registry_readiness(routes)
    assert result["ready"] is True
    assert result["registered"] == 9

    missing_smart_home = [
        route for route in routes if not route.path.startswith("/api/smart-home")
    ]
    failed = lifecycle.route_registry_readiness(missing_smart_home)
    assert failed["ready"] is False
    assert failed["missing"] == ["smart_home"]


@pytest.mark.asyncio
async def test_plugin_without_full_ai_and_memory_wiring_is_not_ready(monkeypatch):
    class PartialPlugin:
        def set_ai_route(self, _route):
            pass

    monkeypatch.setattr(lifecycle, "REQUIRED_CAPABILITIES", {
        "image_lab": ("fake.image_lab", "plugin"),
    })
    monkeypatch.setattr(
        lifecycle.importlib,
        "import_module",
        lambda _name: types.SimpleNamespace(plugin=PartialPlugin()),
    )

    result = await lifecycle.initialize_required_capabilities(object(), object())
    assert result["image_lab"]["ready"] is False
    assert lifecycle.capability_readiness(result)["ready"] is False
