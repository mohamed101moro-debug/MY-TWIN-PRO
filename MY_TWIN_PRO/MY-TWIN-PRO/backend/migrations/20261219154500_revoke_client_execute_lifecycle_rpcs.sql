-- SECURITY DEFINER lifecycle RPCs must be callable only by the trusted backend service role.
REVOKE ALL ON FUNCTION public.commit_twin_life_intention(UUID, JSONB, TEXT, TEXT, TIMESTAMPTZ, INTEGER)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.commit_twin_life_intention(UUID, JSONB, TEXT, TEXT, TIMESTAMPTZ, INTEGER)
  TO service_role;

REVOKE ALL ON FUNCTION public.ensure_twin_entity_identity(UUID)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.ensure_twin_entity_identity(UUID)
  TO service_role;
