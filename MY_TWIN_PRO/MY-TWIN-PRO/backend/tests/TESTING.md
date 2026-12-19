# Backend test strategy

## Unit and contract tests

Run with:

```bash
pytest -q backend/tests
```

The suite must not require production credentials or contact production services. Feature tests inject deterministic AI and memory dependencies. Readiness tests validate configuration without contacting Supabase.

## Isolated Supabase integration tests

Tests marked `integration` run only when both variables point to a dedicated, disposable test project:

- `MYTWIN_TEST_SUPABASE_URL`
- `MYTWIN_TEST_SUPABASE_SERVICE_KEY`

The test fixture maps these values into the Supabase client only for marked tests. Never set them to production credentials. Without both variables, integration tests are reported as skipped with an explicit reason.

GitHub Actions accepts the same values from repository secrets with those exact names. No production secret is required by normal CI.

## Legacy quarantine

`test_api_routes.py` and `test_memory_engine.py` remain excluded from collection because they target removed legacy route and memory-engine contracts. They must be migrated to current public APIs before being re-enabled. This is explicit compatibility debt, not a passing test claim.
