"""Shared pytest fixtures. Integration tests use an isolated, disposable Supabase project only."""
import os
import uuid

import pytest

# Legacy suites target removed contracts; their reactivation is tracked in TESTING.md.
collect_ignore = ["test_api_routes.py", "test_memory_engine.py"]


@pytest.fixture(autouse=True)
def isolated_supabase_for_integration(request, monkeypatch):
    if request.node.get_closest_marker("integration") is None:
        return

    test_url = os.getenv("MYTWIN_TEST_SUPABASE_URL")
    test_key = os.getenv("MYTWIN_TEST_SUPABASE_SERVICE_KEY")
    if not test_url or not test_key:
        pytest.skip(
            "requires MYTWIN_TEST_SUPABASE_URL and MYTWIN_TEST_SUPABASE_SERVICE_KEY "
            "for an isolated test database; production credentials are never used"
        )

    from app.infrastructure.database import supabase_client

    monkeypatch.setattr(supabase_client, "SUPABASE_URL", test_url)
    monkeypatch.setattr(supabase_client, "SUPABASE_SERVICE_KEY", test_key)
    monkeypatch.setattr(supabase_client, "_db", None)


@pytest.fixture
def test_user_id():
    return f"test_{uuid.uuid4().hex[:10]}"


@pytest.fixture
def test_message_ar():
    return "الحمد لله على كل حال، الأيام معدية"


@pytest.fixture
def test_message_en():
    return "I feel really tired today"


@pytest.fixture
def sample_emotion():
    return {"primary": "neutral", "intensity": 0.5, "valence": 0.0}
