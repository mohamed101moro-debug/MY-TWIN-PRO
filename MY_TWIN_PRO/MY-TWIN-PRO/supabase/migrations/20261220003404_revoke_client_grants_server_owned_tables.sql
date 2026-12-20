-- These tables are server-owned. The mobile/web clients access them only through
-- authenticated FastAPI routes using the service-role database client.
-- Keep RLS enabled and remove direct client table privileges; preserve service_role.

REVOKE ALL PRIVILEGES ON TABLE
  public.emotional_memory,
  public.gift_codes,
  public.identity_model,
  public.living_sessions,
  public.memory_summaries,
  public.proactive_notifications,
  public.projects,
  public.raw_conversation_archive,
  public.reflection_insights,
  public.relationship_economy,
  public.relationship_memory,
  public.sacred_moments,
  public.session_emotional_arc,
  public.session_journey,
  public.subscriptions,
  public.tasks,
  public.user_devices,
  public.user_explorer_passes,
  public.user_goals,
  public.user_knowledge,
  public.user_knowledge_state
FROM anon, authenticated;
