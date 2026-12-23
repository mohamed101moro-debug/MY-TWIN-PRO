DO $migration$
DECLARE
  relation_record record;
BEGIN
  FOR relation_record IN
    SELECT n.nspname, c.relname
      FROM pg_class c
      JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = 'public'
       AND c.relkind IN ('r', 'p')
  LOOP
    EXECUTE format(
      'REVOKE TRUNCATE, TRIGGER, REFERENCES, MAINTAIN ON TABLE %I.%I FROM PUBLIC, anon, authenticated',
      relation_record.nspname,
      relation_record.relname
    );
  END LOOP;
END
$migration$;

CREATE OR REPLACE FUNCTION public.rls_auto_enable()
RETURNS event_trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'pg_catalog'
AS $function$
DECLARE
  cmd record;
BEGIN
  FOR cmd IN
    SELECT *
      FROM pg_event_trigger_ddl_commands()
     WHERE command_tag IN ('CREATE TABLE', 'CREATE TABLE AS', 'SELECT INTO')
       AND object_type IN ('table', 'partitioned table')
  LOOP
    IF cmd.schema_name = 'public' THEN
      BEGIN
        EXECUTE format('ALTER TABLE IF EXISTS %s ENABLE ROW LEVEL SECURITY', cmd.object_identity);
        EXECUTE format(
          'REVOKE TRUNCATE, TRIGGER, REFERENCES, MAINTAIN ON TABLE %s FROM PUBLIC, anon, authenticated',
          cmd.object_identity
        );
        RAISE LOG 'rls_auto_enable: enabled RLS and revoked non-row-level client grants on %', cmd.object_identity;
      EXCEPTION
        WHEN OTHERS THEN
          RAISE LOG 'rls_auto_enable: failed to secure public table %', cmd.object_identity;
          RAISE;
      END;
    ELSE
      RAISE LOG 'rls_auto_enable: skip % (schema is not public)', cmd.object_identity;
    END IF;
  END LOOP;
END;
$function$;

REVOKE EXECUTE ON FUNCTION public.rls_auto_enable() FROM PUBLIC, anon, authenticated;
