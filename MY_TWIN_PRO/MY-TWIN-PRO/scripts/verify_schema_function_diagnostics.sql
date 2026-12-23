SELECT p.proname,
       pg_get_function_identity_arguments(p.oid) AS identity_args,
       md5(pg_get_functiondef(p.oid)) AS exact_definition_md5,
       md5((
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
    )) AS canonical_definition_md5,
       p.prosecdef AS security_definer,
       coalesce(array_to_string(p.proconfig, ','), '') AS config,
       has_function_privilege('anon', p.oid, 'EXECUTE') AS anon_execute,
       has_function_privilege('authenticated', p.oid, 'EXECUTE') AS authenticated_execute
FROM pg_proc p
JOIN pg_namespace n ON n.oid=p.pronamespace
WHERE n.nspname='public' AND p.prokind='f'
ORDER BY p.proname, pg_get_function_identity_arguments(p.oid);
