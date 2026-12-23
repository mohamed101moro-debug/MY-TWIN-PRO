WITH idx AS (
  SELECT string_agg(indexname || chr(31) || indexdef, chr(10) ORDER BY indexname) v
  FROM pg_indexes WHERE schemaname='public'
), con AS (
  SELECT string_agg(t.relname || chr(31) || c.conname || chr(31) || c.contype::text || chr(31) || pg_get_constraintdef(c.oid,true), chr(10) ORDER BY t.relname,c.conname) v
  FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid JOIN pg_namespace n ON n.oid=t.relnamespace
  WHERE n.nspname='public'
), fn AS (
  SELECT string_agg(
    p.proname || chr(31) || pg_get_function_identity_arguments(p.oid) || chr(31) ||
    p.prosecdef::text || chr(31) || coalesce(array_to_string(p.proconfig,','),'') || chr(31) ||
    (
      SELECT string_agg(
        CASE
          WHEN m.parts[1] IS NOT NULL THEN m.parts[1]
          WHEN m.parts[3] IS NOT NULL THEN m.parts[3]
          ELSE regexp_replace(
            lower(regexp_replace(m.parts[5], '[[:space:]]+', ' ', 'g')),
            $$[[:space:]]*([,()=;.])[[:space:]]*$$,
            $$\1$$,
            'g'
          )
        END,
        '' ORDER BY m.ord
      )
      FROM regexp_matches(
        pg_get_functiondef(p.oid),
        $$('([^']|'')*')|("([^"]|"")*")|([^'"]+)$$,
        'g'
      ) WITH ORDINALITY AS m(parts, ord)
    ),
    chr(10) ORDER BY p.proname,pg_get_function_identity_arguments(p.oid)
  ) v
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
  WHERE n.nspname='public' AND p.prokind='f'
), tbl AS (
  SELECT string_agg(c.relname || chr(31) || c.relrowsecurity::text || chr(31) || c.relforcerowsecurity::text, chr(10) ORDER BY c.relname) v
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p')
), priv AS (
  SELECT string_agg(t.relname || chr(31) || r.rolname || chr(31) || has_table_privilege(r.rolname,t.oid,'SELECT')::text || chr(31) || has_table_privilege(r.rolname,t.oid,'INSERT')::text || chr(31) || has_table_privilege(r.rolname,t.oid,'UPDATE')::text || chr(31) || has_table_privilege(r.rolname,t.oid,'DELETE')::text, chr(10) ORDER BY t.relname,r.rolname) v
  FROM pg_class t JOIN pg_namespace n ON n.oid=t.relnamespace CROSS JOIN pg_roles r
  WHERE n.nspname='public' AND t.relkind IN ('r','p') AND r.rolname IN ('anon','authenticated')
), fpriv AS (
  SELECT string_agg(p.proname || chr(31) || pg_get_function_identity_arguments(p.oid) || chr(31) || r.rolname || chr(31) || has_function_privilege(r.rolname,p.oid,'EXECUTE')::text, chr(10) ORDER BY p.proname,pg_get_function_identity_arguments(p.oid),r.rolname) v
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace CROSS JOIN pg_roles r
  WHERE n.nspname='public' AND p.prokind='f' AND r.rolname IN ('anon','authenticated')
)
SELECT md5(coalesce(tbl.v,'')) || '|' || md5(coalesce(idx.v,'')) || '|' ||
       md5(coalesce(con.v,'')) || '|' || md5(coalesce(fn.v,'')) || '|' ||
       md5(coalesce(priv.v,'')) || '|' || md5(coalesce(fpriv.v,''))
FROM idx,con,fn,tbl,priv,fpriv;
