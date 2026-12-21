-- MyTwin production migration preflight (READ ONLY).
-- Run with a read-only database role where possible.
-- This script does not apply migrations, modify rows, or change privileges.

WITH expected_migrations(version, migration_kind, production_action) AS (
    VALUES
        ('20261022000000', 'bootstrap_only', 'DO_NOT_APPLY_TO_EXISTING_PRODUCTION'),
        ('20261220220000', 'task_runtime_serialization', 'STAGING_THEN_APPROVED_PRODUCTION_CHANGE'),
        ('20261221000000', 'session_stats_columns', 'STAGING_THEN_APPROVED_PRODUCTION_CHANGE')
),
migration_state AS (
    SELECT e.version, e.migration_kind, e.production_action,
           EXISTS (
               SELECT 1
                 FROM supabase_migrations.schema_migrations m
                WHERE m.version::text = e.version
           ) AS applied
      FROM expected_migrations e
),
expected_functions(signature) AS (
    VALUES
        ('public.claim_next_twin_task_step(uuid,uuid,integer)'),
        ('public.transition_twin_task_step(uuid,uuid,uuid,uuid,text,uuid,jsonb,text)'),
        ('public.resolve_twin_task_approval_step(uuid,uuid,boolean,jsonb,text)'),
        ('public.cancel_twin_task_run(uuid,uuid)')
),
function_definitions AS (
    SELECT e.signature,
           p.oid,
           CASE WHEN p.oid IS NULL THEN ''
                ELSE upper(pg_get_functiondef(p.oid))
           END AS definition,
           p.prosecdef AS security_definer,
           p.proconfig AS function_settings
      FROM expected_functions e
      LEFT JOIN pg_proc p ON p.oid = to_regprocedure(e.signature)
),
function_state AS (
    SELECT signature,
           oid IS NOT NULL AS exists,
           CASE
             WHEN position('FROM PUBLIC.TWIN_TASK_RUNS' IN definition) = 0
               OR position('FOR UPDATE' IN definition) = 0
             THEN false
             ELSE position('FOR UPDATE' IN definition)
                    > position('FROM PUBLIC.TWIN_TASK_RUNS' IN definition)
              AND (
                    position('UPDATE PUBLIC.TWIN_TASK_STEPS' IN definition) = 0
                    OR position('FOR UPDATE' IN definition)
                       < position('UPDATE PUBLIC.TWIN_TASK_STEPS' IN definition)
                  )
           END AS locks_run_before_step_mutation,
           COALESCE(security_definer, false) AS security_definer,
           COALESCE(function_settings @> ARRAY['search_path=public, pg_temp'], false)
             AS fixed_search_path,
           COALESCE(has_function_privilege('anon', oid, 'EXECUTE'), false) AS anon_execute,
           COALESCE(has_function_privilege('authenticated', oid, 'EXECUTE'), false)
             AS authenticated_execute,
           COALESCE(has_function_privilege('service_role', oid, 'EXECUTE'), false)
             AS service_role_execute
      FROM function_definitions
),
required_columns(column_name) AS (
    VALUES ('total_sessions'), ('total_session_time')
),
column_state AS (
    SELECT r.column_name,
           c.column_name IS NOT NULL AS exists
      FROM required_columns r
      LEFT JOIN information_schema.columns c
        ON c.table_schema = 'public'
       AND c.table_name = 'twin_internal_states'
       AND c.column_name = r.column_name
),
trigger_state AS (
    SELECT t.tgname AS trigger_name,
           t.tgenabled AS enabled,
           pg_get_triggerdef(t.oid) AS definition
      FROM pg_trigger t
     WHERE t.tgrelid = to_regclass('public.living_sessions')
       AND NOT t.tgisinternal
       AND t.tgname IN ('trg_session_duration', 'trg_update_session_stats')
)
SELECT jsonb_build_object(
    'migration_state',
      (SELECT jsonb_agg(to_jsonb(migration_state) ORDER BY version)
         FROM migration_state),
    'task_rpc_state',
      (SELECT jsonb_agg(to_jsonb(function_state) ORDER BY signature)
         FROM function_state),
    'session_stats_columns',
      (SELECT jsonb_agg(to_jsonb(column_state) ORDER BY column_name)
         FROM column_state),
    'session_triggers',
      (SELECT jsonb_agg(to_jsonb(trigger_state) ORDER BY trigger_name)
         FROM trigger_state),
    'task_tables',
      (SELECT jsonb_agg(jsonb_build_object(
          'table_name', name,
          'exists', to_regclass('public.' || name) IS NOT NULL
       ) ORDER BY name)
         FROM unnest(ARRAY[
           'action_approvals', 'twin_task_runs', 'twin_task_steps'
         ]) AS name),
    'warning',
      'Read-only preflight only. Never apply the bootstrap baseline to an existing production database.'
) AS preflight_report;
