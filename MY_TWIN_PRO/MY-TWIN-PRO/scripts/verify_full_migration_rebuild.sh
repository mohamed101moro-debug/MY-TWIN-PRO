#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(pwd)"
cd "$ROOT_DIR"

MIGRATION_DIR="supabase/migrations"
mapfile -t MIGRATIONS < <(find "$MIGRATION_DIR" -maxdepth 1 -type f -name '*.sql' -print | sort)
if [ "${#MIGRATIONS[@]}" -eq 0 ]; then
  echo "No SQL migrations found." >&2
  exit 2
fi

EXPECTED_VERSIONS="$RUNNER_TEMP/mytwin-expected-migrations.txt"
ACTUAL_VERSIONS="$RUNNER_TEMP/mytwin-actual-migrations.txt"
: > "$EXPECTED_VERSIONS"
for migration in "${MIGRATIONS[@]}"; do
  basename "$migration" | sed -E 's/^([0-9]+)_.*/\1/' >> "$EXPECTED_VERSIONS"
done
sort -u "$EXPECTED_VERSIONS" -o "$EXPECTED_VERSIONS"
if [ "$(wc -l < "$EXPECTED_VERSIONS" | tr -d ' ')" -ne "${#MIGRATIONS[@]}" ]; then
  echo "Duplicate or malformed migration version detected." >&2
  exit 2
fi

DB_CONTAINER="$(docker ps --format '{{.Names}}' | grep -E '^supabase_db_' | head -n 1)"
test -n "$DB_CONTAINER"
docker exec "$DB_CONTAINER" psql -U postgres -d postgres -At -v ON_ERROR_STOP=1 \
  -c "SELECT version::text FROM supabase_migrations.schema_migrations ORDER BY version" \
  > "$ACTUAL_VERSIONS"
diff -u "$EXPECTED_VERSIONS" "$ACTUAL_VERSIONS"

EXPECTED_TABLES=(
  action_approvals ad_views capability_passes daily_usage emotional_memory gift_codes
  identity_model identity_versions lifecycle_intention_receipts living_sessions
  memory_graph_edges memory_graph_nodes memory_summaries person_emotion_links person_nodes
  proactive_notifications profiles projects purchase_history purchase_token_claims
  raw_conversation_archive referral_codes referral_redemptions referral_rewards
  reflection_insights relationship_economy relationship_memory sacred_moments
  session_emotional_arc session_journey subscriptions tasks twin_entity_identity
  twin_events twin_internal_states twin_personalities twin_task_runs twin_task_steps
  user_consents user_devices user_explorer_passes user_files user_fingerprints
  user_goals user_knowledge user_knowledge_state working_memory
)
TABLE_SQL="$(printf "'%s'," "${EXPECTED_TABLES[@]}" | sed 's/,$//')"
MISSING_TABLES="$(docker exec "$DB_CONTAINER" psql -U postgres -d postgres -At -v ON_ERROR_STOP=1 \
  -c "SELECT string_agg(t.name, ',') FROM unnest(ARRAY[$TABLE_SQL]::text[]) AS t(name) WHERE to_regclass('public.' || t.name) IS NULL" | tr -d '[:space:]')"
if [ -n "$MISSING_TABLES" ]; then
  echo "Missing public tables after clean rebuild: $MISSING_TABLES" >&2
  exit 1
fi

RLS_MISSING="$(docker exec "$DB_CONTAINER" psql -U postgres -d postgres -At -v ON_ERROR_STOP=1 \
  -c "SELECT string_agg(t.name, ',') FROM unnest(ARRAY[$TABLE_SQL]::text[]) AS t(name) JOIN pg_class c ON c.oid=to_regclass('public.' || t.name) WHERE NOT c.relrowsecurity" | tr -d '[:space:]')"
if [ -n "$RLS_MISSING" ]; then
  echo "RLS is not enabled after clean rebuild: $RLS_MISSING" >&2
  exit 1
fi

PROFILE_COLUMNS="$(docker exec "$DB_CONTAINER" psql -U postgres -d postgres -At -v ON_ERROR_STOP=1 \
  -c "SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='profiles' AND column_name IN ('status','deleted_at','deletion_started_at')")"
test "$PROFILE_COLUMNS" = "3"

METADATA_COUNTS="$(docker exec "$DB_CONTAINER" psql -U postgres -d postgres -At -F '|' -v ON_ERROR_STOP=1 \
  -c "SELECT
    (SELECT count(*) FROM pg_indexes WHERE schemaname='public'),
    (SELECT count(*) FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname='public'),
    (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind='f'),
    (SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND NOT t.tgisinternal),
    (SELECT count(*) FROM pg_event_trigger),
    (SELECT count(*) FROM pg_policies WHERE schemaname='public')")"
EXPECTED_METADATA_COUNTS="138|131|13|2|7|0"
if [ "$METADATA_COUNTS" != "$EXPECTED_METADATA_COUNTS" ]; then
  echo "Schema object counts differ from the live production catalog: expected $EXPECTED_METADATA_COUNTS, got $METADATA_COUNTS" >&2
  echo "Rebuilt public indexes:" >&2
  docker exec "$DB_CONTAINER" psql -U postgres -d postgres -At -v ON_ERROR_STOP=1 \
    -c "SELECT indexname FROM pg_indexes WHERE schemaname='public' ORDER BY indexname" >&2
  exit 1
fi

OBJECT_MANIFEST="$(docker exec -i "$DB_CONTAINER" psql -U postgres -d postgres -At -v ON_ERROR_STOP=1 < scripts/verify_schema_object_manifest.sql | tr -d '[:space:]')"
EXPECTED_OBJECT_MANIFEST="adf4570d4c84a076b42f84ccb92fb48d|95e1e7a0799091dbd180c4527a71db0a|a48291a7b7fb3a97f61ec96a7c2e6183|2f460fafd739d8c494025fdc50ff985b|f3722605ebdb25475d5990329c79dbaf|05204da8d40d1cba4adde70f839ee522"
if [ "$OBJECT_MANIFEST" != "$EXPECTED_OBJECT_MANIFEST" ]; then
  echo "Schema object definitions or client grants differ from the reviewed production manifest." >&2
  echo "Expected: $EXPECTED_OBJECT_MANIFEST" >&2
  echo "Actual:   $OBJECT_MANIFEST" >&2
  echo "Per-function diagnostic (name | identity args | exact definition md5 | normalized definition md5 | security definer | config | anon execute | authenticated execute):" >&2
  docker exec "$DB_CONTAINER" psql -U postgres -d postgres -At -F '|' -v ON_ERROR_STOP=1 \
    -c "SELECT p.proname, pg_get_function_identity_arguments(p.oid), md5(pg_get_functiondef(p.oid)), md5(regexp_replace(pg_get_functiondef(p.oid), \$\$('([^']|'')*')|[[:space:]]+\$\$, \$\$\\1 \$\$, 'g')), p.prosecdef, coalesce(array_to_string(p.proconfig, ','), ''), has_function_privilege('anon', p.oid, 'EXECUTE'), has_function_privilege('authenticated', p.oid, 'EXECUTE') FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind='f' ORDER BY p.proname, pg_get_function_identity_arguments(p.oid)" >&2
  exit 1
fi

BUCKET_PUBLIC="$(docker exec "$DB_CONTAINER" psql -U postgres -d postgres -At -v ON_ERROR_STOP=1 \
  -c "SELECT public::text FROM storage.buckets WHERE id='mytwin-private-files'")"
test "$BUCKET_PUBLIC" = "false"

echo "PASS: clean rebuild applied ${#MIGRATIONS[@]} migrations and verified ${#EXPECTED_TABLES[@]} public tables, RLS, account lifecycle columns, and private storage bucket."
