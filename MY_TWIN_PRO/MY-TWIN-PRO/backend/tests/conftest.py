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

    production_url = (supabase_client.SUPABASE_URL or "").rstrip("/")
    production_key = supabase_client.SUPABASE_SERVICE_KEY or ""
    if test_url.rstrip("/") == production_url or test_key == production_key:
        pytest.fail("TCMA integration tests refuse production Supabase credentials")

    monkeypatch.setattr(supabase_client, "SUPABASE_URL", test_url)
    monkeypatch.setattr(supabase_client, "SUPABASE_SERVICE_KEY", test_key)
    monkeypatch.setattr(supabase_client, "_db", None)


@pytest.fixture
def test_user_id(request):
    """Use UUIDs for unit tests; create/clean a profile only for isolated DB tests."""
    user_id = str(uuid.uuid4())
    if request.node.get_closest_marker("integration") is None:
        yield user_id
        return

    from app.infrastructure.database.supabase_client import get_db

    db = get_db()
    db.table("profiles").insert({"id": user_id, "status": "active"}).execute()
    try:
        yield user_id
    finally:
        for table in (
            "person_emotion_links",
            "memory_graph_edges",
            "memory_graph_nodes",
            "person_nodes",
            "identity_model",
            "relationship_memory",
            "emotional_memory",
            "reflection_insights",
            "raw_conversation_archive",
            "user_knowledge_state",
            "identity_versions",
            "twin_events",
        ):
            try:
                db.table(table).delete().eq("user_id", user_id).execute()
            except Exception:
                # Cleanup continues so one absent optional table cannot strand
                # the synthetic profile or other test fixtures.
                pass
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
