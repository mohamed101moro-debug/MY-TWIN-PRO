-- All public-schema application data is served by authenticated FastAPI routes
-- using the service_role client. No app client performs direct Supabase data access.
-- Keep RLS enabled on every table, but remove authenticated self-service policies:
-- the API is the only supported data plane and service_role bypasses RLS.
DO $$
DECLARE
  policy_row record;
BEGIN
  FOR policy_row IN
    SELECT schemaname, tablename, policyname
    FROM pg_policies
    WHERE schemaname = 'public'
  LOOP
    EXECUTE format(
      'DROP POLICY IF EXISTS %I ON %I.%I',
      policy_row.policyname,
      policy_row.schemaname,
      policy_row.tablename
    );
  END LOOP;
END
$$;
