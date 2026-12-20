"""Shared pytest fixtures. Integration tests use an isolated, disposable Supabase project only."""
import os
import uuid

import pytest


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
def test_user_id(request, isolated_supabase_for_integration):
    """Create an isolated profile row so UUID-backed TCMA FKs are valid."""
    user_id = str(uuid.uuid4())
    if request.node.get_closest_marker("integration") is None:
        yield user_id
        return

    from app.infrastructure.database.supabase_client import get_db

    db = get_db()
    db.table("profiles").insert({
        "id": user_id,
        "full_name": "TCMA Integration Test",
    }).execute()
    yield user_id

    # emotional_memory intentionally stores user_id as text and has no profile FK.
    # Delete those rows explicitly; profile deletion cascades through UUID-owned tables.
    try:
        db.table("emotional_memory").delete().eq("user_id", user_id).execute()
    finally:
        db.table("profiles").delete().eq("id", user_id).execute()


@pytest.fixture
def test_message_ar():
    return "الحمد لله على كل حال، الأيام معدية"


@pytest.fixture
def test_message_en():
    return "I feel really tired today"


@pytest.fixture
def sample_emotion():
    return {"primary": "neutral", "intensity": 0.5, "valence": 0.0}
