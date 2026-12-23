from app.core.account_data_inventory import (
    ACCOUNT_TABLES,
    DELETION_USER_TABLES,
    EXPORT_TABLES,
)


def test_account_inventory_covers_current_user_owned_schema():
    expected = {
        "action_approvals", "ad_views", "capability_passes", "daily_usage",
        "emotional_memory", "identity_model", "identity_versions",
        "lifecycle_intention_receipts", "living_sessions", "memory_graph_edges",
        "memory_graph_nodes", "memory_summaries", "person_emotion_links",
        "person_nodes", "proactive_notifications", "projects", "purchase_history",
        "purchase_token_claims", "raw_conversation_archive", "referral_codes",
        "referral_redemptions", "referral_rewards", "reflection_insights",
        "relationship_economy", "relationship_memory", "sacred_moments",
        "session_emotional_arc", "session_journey", "subscriptions", "tasks", "telegram_link_codes",
        "twin_entity_identity", "twin_events", "twin_internal_states",
        "twin_personalities", "twin_task_runs", "twin_task_steps", "user_consents",
        "user_devices", "user_explorer_passes", "user_files", "user_fingerprints",
        "user_goals", "user_knowledge", "user_knowledge_state", "working_memory",
    }
    assert set(ACCOUNT_TABLES) == expected
    assert set(DELETION_USER_TABLES) == expected
    assert {table.name for table in EXPORT_TABLES.values()} == expected


def test_every_account_table_has_owner_and_deterministic_primary_key_order():
    for name, table in ACCOUNT_TABLES.items():
        assert table.owner_columns, name
        assert table.order_columns, name
        assert table.primary_key, name
        assert table.order_columns[-len(table.primary_key):] == table.primary_key, name


def test_shared_gift_codes_are_anonymized_not_deleted():
    assert "gift_codes" not in ACCOUNT_TABLES
    assert "gift_codes" not in DELETION_USER_TABLES
