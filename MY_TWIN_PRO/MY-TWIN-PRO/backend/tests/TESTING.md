# Backend test strategy

## Unit and contract tests

Run with:

```bash
pytest -q backend/tests
```

The suite must not require production credentials or contact production services. Feature tests inject deterministic AI and memory dependencies. API contract tests exercise public health endpoints and assert authentication boundaries for protected routes. TCMA tests use fake database adapters for user/engine isolation. Private file storage tests use a fake storage/database adapter to verify owner-scoped listing, signed downloads, and deletion, including cross-account denial without touching another user's object.

## Isolated Supabase integration tests

Tests marked `integration` run only when both variables point to a dedicated, disposable test project:

- `MYTWIN_TEST_SUPABASE_URL`
- `MYTWIN_TEST_SUPABASE_SERVICE_KEY`

The test fixture maps these values into the Supabase client only for marked tests. Never set them to production credentials. Without both variables, integration tests are reported as skipped with an explicit reason.

GitHub Actions accepts the same values from repository secrets with those exact names. No production secret is required by normal CI.

## Legacy contract migration

The historical API and memory tests have been rewritten against the current FastAPI and TCMA interfaces and are included in normal pytest collection. The removed `backend.memory_engine` import and obsolete route assumptions are not retained.
