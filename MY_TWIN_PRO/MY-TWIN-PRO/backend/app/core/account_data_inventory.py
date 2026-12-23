"""Canonical account-owned data contract.

This inventory is aligned to the current public schema (48 tables) rather than
historical snapshots. Every user-owned table is explicitly scoped by one or more
owner columns. Shared gift codes are not deleted; only their user reference is
anonymized. Export ordering always includes the complete primary key as a
deterministic tie-breaker.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class AccountTable:
    name: str
    owner_columns: tuple[str, ...]
    export_key: str
    order_columns: tuple[str, ...]
    primary_key: tuple[str, ...]
    sensitive_columns: tuple[str, ...] = ()


# Deletion order respects restrictive and dependent foreign keys in the current
# schema. Profiles and Supabase Auth users are deliberately deleted last.
_ACCOUNT_TABLE_ROWS = (
    AccountTable("action_approvals", ("user_id",), "action_approvals", ("created_at", "id"), ("id",)),
    AccountTable("ad_views", ("user_id",), "ad_views", ("created_at", "id"), ("id",)),
    AccountTable("capability_passes", ("user_id",), "capability_passes", ("updated_at", "user_id", "capability"), ("user_id", "capability")),
    AccountTable("daily_usage", ("user_id",), "daily_usage", ("date", "id"), ("id",)),
    AccountTable("emotional_memory", ("user_id",), "emotional_memory", ("created_at", "id"), ("id",)),
    AccountTable("identity_model", ("user_id",), "identity_model", ("created_at", "id"), ("id",)),
    AccountTable("identity_versions", ("user_id",), "identity_versions", ("ts", "id"), ("id",)),
    AccountTable("lifecycle_intention_receipts", ("user_id",), "lifecycle_receipts", ("accepted_at", "user_id", "dedupe_key"), ("user_id", "dedupe_key")),
    AccountTable("living_sessions", ("user_id",), "living_sessions", ("started_at", "id"), ("id",)),
    AccountTable("memory_graph_edges", ("user_id",), "memory_graph_edges", ("created_at", "id"), ("id",)),
    AccountTable("memory_graph_nodes", ("user_id",), "memory_graph_nodes", ("created_at", "id"), ("id",)),
    AccountTable("memory_summaries", ("user_id",), "memory_summaries", ("compressed_at", "user_id"), ("user_id",)),
    AccountTable("person_emotion_links", ("user_id",), "person_emotion_links", ("created_at", "id"), ("id",)),
    AccountTable("person_nodes", ("user_id",), "people_network", ("created_at", "id"), ("id",)),
    AccountTable("proactive_notifications", ("user_id",), "proactive_notifications", ("created_at", "id"), ("id",)),
    AccountTable("projects", ("user_id",), "projects", ("created_at", "id"), ("id",)),
    AccountTable("purchase_history", ("user_id",), "purchase_history", ("verified_at", "id"), ("id",), ("purchase_token", "token_hash")),
    AccountTable("purchase_token_claims", ("user_id",), "purchase_token_claims", ("created_at", "token_hash"), ("token_hash",), ("token_hash",)),
    AccountTable("raw_conversation_archive", ("user_id",), "raw_conversations", ("created_at", "id"), ("id",)),
    AccountTable("referral_codes", ("user_id",), "referral_codes", ("created_at", "id"), ("id",)),
    AccountTable("referral_redemptions", ("referrer_id", "referred_user_id"), "referral_redemptions", ("redeemed_at", "id"), ("id",)),
    AccountTable("referral_rewards", ("user_id",), "referral_rewards", ("created_at", "id"), ("id",)),
    AccountTable("reflection_insights", ("user_id",), "reflections", ("last_observed", "id"), ("id",)),
    AccountTable("relationship_economy", ("user_id",), "relationship_economy", ("updated_at", "user_id"), ("user_id",)),
    AccountTable("relationship_memory", ("user_id",), "relationship_memory", ("created_at", "id"), ("id",)),
    AccountTable("sacred_moments", ("user_id",), "sacred_moments", ("occurred_at", "id"), ("id",)),
    AccountTable("session_emotional_arc", ("user_id",), "session_emotional_arc", ("recorded_at", "id"), ("id",)),
    AccountTable("session_journey", ("user_id",), "session_journey", ("entered_at", "id"), ("id",)),
    AccountTable("subscriptions", ("user_id",), "subscriptions", ("start_date", "id"), ("id",)),
    AccountTable("tasks", ("user_id",), "tasks", ("created_at", "id"), ("id",)),
    AccountTable("telegram_link_codes", ("user_id",), "telegram_link_codes", ("created_at", "id"), ("id",), ("code_hash",)),
    AccountTable("twin_entity_identity", ("user_id",), "entity_identity", ("created_at", "entity_id"), ("entity_id",)),
    AccountTable("twin_events", ("user_id",), "twin_events", ("ts", "id"), ("id",)),
    AccountTable("twin_internal_states", ("user_id",), "twin_internal_states", ("updated_at", "id"), ("id",)),
    AccountTable("twin_personalities", ("user_id",), "twin_personalities", ("created_at", "id"), ("id",)),
    AccountTable("twin_task_runs", ("user_id",), "twin_task_runs", ("created_at", "id"), ("id",)),
    AccountTable("twin_task_steps", ("user_id",), "twin_task_steps", ("created_at", "id"), ("id",)),
    AccountTable("user_consents", ("user_id",), "user_consents", ("updated_at", "user_id", "scope"), ("user_id", "scope")),
    AccountTable("user_devices", ("user_id",), "user_devices", ("updated_at", "id"), ("id",), ("push_token", "purchase_token")),
    AccountTable("user_explorer_passes", ("user_id",), "user_explorer_passes", ("updated_at", "id"), ("id",)),
    AccountTable("user_files", ("user_id",), "files", ("created_at", "id"), ("id",)),
    AccountTable("user_fingerprints", ("user_id",), "user_fingerprints", ("created_at", "id"), ("id",), ("fingerprint_hash",)),
    AccountTable("user_goals", ("user_id",), "goals", ("created_at", "id"), ("id",)),
    AccountTable("user_knowledge", ("user_id",), "user_knowledge", ("updated_at", "user_id"), ("user_id",)),
    AccountTable("user_knowledge_state", ("user_id",), "knowledge_state", ("updated_at", "id"), ("id",)),
    AccountTable("working_memory", ("user_id",), "working_memory", ("created_at", "id"), ("id",)),
)

# Referral redemptions must be removed before referral_codes because the current
# schema has a RESTRICT foreign key from redemptions to referral_codes.
_DELETION_PRIORITY = (
    "action_approvals",
    "twin_task_steps",
    "twin_task_runs",
    "referral_redemptions",
    "referral_codes",
    "person_emotion_links",
    "sacred_moments",
    "session_emotional_arc",
    "session_journey",
    "living_sessions",
)

_ACCOUNT_BY_NAME = {item.name: item for item in _ACCOUNT_TABLE_ROWS}
DELETION_USER_TABLES = tuple(
    _DELETION_PRIORITY
    + tuple(item.name for item in _ACCOUNT_TABLE_ROWS if item.name not in _DELETION_PRIORITY)
)
ACCOUNT_TABLES = _ACCOUNT_BY_NAME
EXPORT_TABLES = {item.export_key: item for item in _ACCOUNT_TABLE_ROWS}
EXPORT_NOT_COVERED_TABLES: tuple[str, ...] = ()
EXPORT_PAGE_SIZE = 500
EXPORT_MAX_RECORDS = 50_000
ACCOUNT_PROFILE_REQUIRED_COLUMNS = (
    "id", "status", "deleted_at", "deletion_started_at", "telegram_chat_id",
)
# The live catalog was inspected when this contract was authored. Runtime and
# CI verifiers must still validate it against each target database before P0
# deletion is enabled there.
ACCOUNT_SCHEMA_CONTRACT_VERSION = "2026-12-23.1"
