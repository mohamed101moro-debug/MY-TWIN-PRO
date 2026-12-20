-- MyTwin public-schema data is accessible only through authenticated FastAPI.
-- Backend uses the service_role database client, which bypasses RLS.
-- Keep RLS enabled but remove authenticated self-service policies so accidental
-- future client grants still fail closed.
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
